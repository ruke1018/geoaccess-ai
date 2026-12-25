"""SEMAS (소상공인시장진흥공단 상가정보) store ingestion & Kakao geocoding fallback."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests

SEMAS_UPJONG_ENDPOINT = (
    "https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInUpjong"
)
KAKAO_KEYWORD_ENDPOINT = "https://dapi.kakao.com/v2/local/search/keyword.json"

# Column normalization map for official SEMAS CSV downloads (Korean & English API fields)
SEMAS_COLUMN_MAP = {
    "bizesId": "store_id",
    "상가업소번호": "store_id",
    "bizesNm": "store_name",
    "상호명": "store_name",
    "brchNm": "branch_name",
    "지점명": "branch_name",
    "indsSclsNm": "industry_name",
    "상권업종소분류명": "industry_name",
    "indsSclsCd": "industry_code",
    "상권업종소분류코드": "industry_code",
    "adongCd": "admdong_code",
    "행정동코드": "admdong_code",
    "adongNm": "admdong_name",
    "행정동명": "admdong_name",
    "rdnmAdr": "road_address",
    "도로명주소": "road_address",
    "lnoAdr": "jibun_address",
    "지번주소": "jibun_address",
    "lon": "lon",
    "경도": "lon",
    "lat": "lat",
    "위도": "lat",
}


class SEMASAPIError(RuntimeError):
    """Raised when SEMAS API fails or returns an invalid payload."""


class SEMASStoreClient:
    """Client for 소상공인시장진흥공단 상가(상권)정보 API."""

    def __init__(
        self,
        api_key: str | None,
        timeout_sec: float = 15.0,
        max_retries: int = 3,
        session: requests.Session | None = None,
    ) -> None:
        self.api_key = api_key
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self.session = session or requests.Session()

    def fetch_convenience_stores(
        self,
        upjong_code: str = "G20405",
        num_of_rows: int = 1000,
        max_pages: int = 100,
    ) -> pd.DataFrame:
        """Fetch convenience store records from SEMAS API with retry & pagination."""
        if not self.api_key:
            raise SEMASAPIError(
                "SEMAS_API_KEY (or DATA_GO_KR_API_KEY) is not configured in environment variables."
            )

        rows: list[dict[str, Any]] = []
        for page_no in range(1, max_pages + 1):
            params = {
                "serviceKey": self.api_key,
                "divId": "indsSclsCd",
                "key": upjong_code,
                "numOfRows": num_of_rows,
                "pageNo": page_no,
                "type": "json",
            }
            payload = self._request_with_retry(params)
            body = payload.get("body") or {}
            items = body.get("items") or []
            if not items:
                break
            rows.extend(items)
            total_count = int(body.get("totalCount") or 0)
            if len(rows) >= total_count or len(items) < num_of_rows:
                break

        if not rows:
            return pd.DataFrame(columns=list(set(SEMAS_COLUMN_MAP.values())))
        return normalize_semas_dataframe(pd.DataFrame(rows))

    def _request_with_retry(self, params: dict[str, Any]) -> dict[str, Any]:
        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.get(
                    SEMAS_UPJONG_ENDPOINT, params=params, timeout=self.timeout_sec
                )
                resp.raise_for_status()
                data = resp.json()
                header = data.get("header") or {}
                result_code = str(header.get("resultCode", "00"))
                if result_code not in {"00", "03"}:
                    raise SEMASAPIError(
                        f"SEMAS API error {result_code}: {header.get('resultMsg', 'unknown')}"
                    )
                return data
            except (requests.RequestException, ValueError, SEMASAPIError) as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(min(2.0 ** (attempt - 1), 4.0))
        raise SEMASAPIError(f"SEMAS API request failed after {self.max_retries} attempts: {last_err}")


class KakaoGeocoder:
    """Fallback geocoder using Kakao Local Keyword Search API for missing coordinates."""

    def __init__(
        self,
        rest_api_key: str | None,
        timeout_sec: float = 10.0,
        session: requests.Session | None = None,
    ) -> None:
        self.rest_api_key = rest_api_key
        self.timeout_sec = timeout_sec
        self.session = session or requests.Session()

    def geocode_store(self, store_name: str, region_hint: str = "") -> tuple[float, float] | None:
        """Return (lon, lat) from Kakao keyword search, or None if unavailable/unfound."""
        if not self.rest_api_key:
            return None
        query = f"{region_hint} {store_name}".strip()
        try:
            resp = self.session.get(
                KAKAO_KEYWORD_ENDPOINT,
                headers={"Authorization": f"KakaoAK {self.rest_api_key}"},
                params={"query": query, "category_group_code": "CS2", "size": 1},
                timeout=self.timeout_sec,
            )
            resp.raise_for_status()
            docs = resp.json().get("documents") or []
            if not docs:
                return None
            return float(docs[0]["x"]), float(docs[0]["y"])
        except (requests.RequestException, KeyError, ValueError):
            return None


def normalize_semas_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize column names and merge branch names for SEMAS store tables."""
    renamed = df.rename(columns={k: v for k, v in SEMAS_COLUMN_MAP.items() if k in df.columns}).copy()
    for col in ("store_id", "store_name", "branch_name", "industry_name", "admdong_code", "road_address"):
        if col not in renamed.columns:
            renamed[col] = ""
    if "lon" not in renamed.columns:
        renamed["lon"] = pd.NA
    if "lat" not in renamed.columns:
        renamed["lat"] = pd.NA

    # Combine store_name + branch_name if branch_name isn't already included
    def _full_name(row: pd.Series) -> str:
        base = str(row.get("store_name") or "").strip()
        branch = str(row.get("branch_name") or "").strip()
        if branch and branch not in base and branch.lower() != "nan":
            return f"{base} {branch}".strip()
        return base

    renamed["full_name"] = renamed.apply(_full_name, axis=1)
    renamed["lon"] = pd.to_numeric(renamed["lon"], errors="coerce")
    renamed["lat"] = pd.to_numeric(renamed["lat"], errors="coerce")
    return renamed


def load_semas_csv(csv_path: Path) -> pd.DataFrame:
    """Load an official SEMAS CSV download with automatic Korean encoding fallback."""
    if not csv_path.exists():
        raise FileNotFoundError(f"SEMAS CSV file not found: {csv_path}")
    last_err: Exception | None = None
    for enc in ("utf-8-sig", "cp949", "euc-kr", "utf-8"):
        try:
            raw = pd.read_csv(csv_path, encoding=enc, low_memory=False)
            return normalize_semas_dataframe(raw)
        except UnicodeDecodeError as exc:
            last_err = exc
    raise UnicodeDecodeError("utf-8", b"", 0, 1, f"Unable to decode {csv_path}: {last_err}")
