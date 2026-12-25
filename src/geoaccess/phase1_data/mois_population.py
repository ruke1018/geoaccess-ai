"""MOIS (행정안전부) resident registration population ingestion and validation."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from geoaccess.models import DataMode, PopulationQualityReport

MOIS_API_ENDPOINT = (
    "https://apis.data.go.kr/1741000/stdgPpltnHhStus/selectStdgPpltnHhStus"
)

MOIS_COLUMN_MAP = {
    "행정기관코드": "admdong_code",
    "admdong_code": "admdong_code",
    "adongCd": "admdong_code",
    "행정기관": "region_full_name",
    "admdong_name": "admdong_name",
    "시도명": "sido",
    "sido": "sido",
    "시군구명": "sigungu",
    "sigungu": "sigungu",
    "읍면동명": "eupmyeondong",
    "총인구수": "population",
    "총인구": "population",
    "totNmprCnt": "population",
    "population": "population",
    "세대수": "households",
    "hhCnt": "households",
    "households": "households",
    "is_island": "is_island",
}


class MOISAPIError(RuntimeError):
    """Raised when MOIS population API fails."""


class MOISPopulationClient:
    """Client for 행정안전부 주민등록 인구 및 세대현황 API."""

    def __init__(
        self,
        api_key: str | None,
        timeout_sec: float = 15.0,
        session: requests.Session | None = None,
    ) -> None:
        self.api_key = api_key
        self.timeout_sec = timeout_sec
        self.session = session or requests.Session()

    def fetch_population(self, reg_year_month: str = "202610", page_size: int = 1000) -> pd.DataFrame:
        if not self.api_key:
            raise MOISAPIError(
                "MOIS_API_KEY (or DATA_GO_KR_API_KEY) is not configured in environment variables."
            )
        rows: list[dict[str, Any]] = []
        for page_no in range(1, 50):
            resp = self.session.get(
                MOIS_API_ENDPOINT,
                params={
                    "serviceKey": self.api_key,
                    "srchFrYm": reg_year_month,
                    "srchToYm": reg_year_month,
                    "numOfRows": page_size,
                    "pageNo": page_no,
                    "type": "JSON",
                },
                timeout=self.timeout_sec,
            )
            resp.raise_for_status()
            payload = resp.json()
            items = (
                payload.get("Response", {}).get("items", {}).get("item")
                or payload.get("body", {}).get("items")
                or []
            )
            if isinstance(items, dict):
                items = [items]
            if not items:
                break
            rows.extend(items)
            if len(items) < page_size:
                break
        return normalize_mois_dataframe(pd.DataFrame(rows))


def _parse_korean_int(val: Any) -> float:
    if pd.isna(val):
        return float("nan")
    cleaned = re.sub(r"[,\s]", "", str(val))
    try:
        return float(cleaned)
    except ValueError:
        return float("nan")


def normalize_mois_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    renamed = df.rename(columns={k: v for k, v in MOIS_COLUMN_MAP.items() if k in df.columns}).copy()
    if "admdong_code" not in renamed.columns:
        raise ValueError("MOIS population dataset requires 'admdong_code' (행정기관코드) column.")
    renamed["admdong_code"] = renamed["admdong_code"].astype(str).str.strip().str.zfill(10)
    if "population" not in renamed.columns:
        raise ValueError("MOIS population dataset requires 'population' (총인구수) column.")
    renamed["population"] = renamed["population"].apply(_parse_korean_int)
    if "households" in renamed.columns:
        renamed["households"] = renamed["households"].apply(_parse_korean_int)
    else:
        renamed["households"] = pd.NA
    if "is_island" not in renamed.columns:
        renamed["is_island"] = False
    if "admdong_name" not in renamed.columns:
        if "region_full_name" in renamed.columns:
            renamed["admdong_name"] = renamed["region_full_name"].astype(str).str.strip()
        else:
            renamed["admdong_name"] = renamed["admdong_code"]
    return renamed


def load_mois_population_csv(csv_path: Path) -> pd.DataFrame:
    if not csv_path.exists():
        raise FileNotFoundError(f"MOIS CSV file not found: {csv_path}")
    for enc in ("utf-8-sig", "cp949", "euc-kr", "utf-8"):
        try:
            raw = pd.read_csv(csv_path, encoding=enc)
            return normalize_mois_dataframe(raw)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", b"", 0, 1, f"Unable to decode {csv_path}")


def clean_and_audit_population(
    df: pd.DataFrame,
    source: str,
    data_mode: DataMode,
    reference_date: str,
) -> tuple[pd.DataFrame, PopulationQualityReport]:
    """Validate population rows, drop missing/negative values, deduplicate dong codes."""
    raw_count = len(df)
    working = df.copy()
    missing_mask = working["population"].isna() | (working["population"] < 0)
    missing_count = int(missing_mask.sum())
    working = working[~missing_mask].copy()

    dup_mask = working.duplicated(subset=["admdong_code"], keep="first")
    dup_count = int(dup_mask.sum())
    working = working[~dup_mask].copy()

    working["population"] = working["population"].round().astype(int)
    report = PopulationQualityReport(
        source=source,
        data_mode=data_mode,
        reference_date=reference_date,
        raw_dong_count=raw_count,
        missing_population_count=missing_count,
        missing_rate=round(missing_count / raw_count, 4) if raw_count else 0.0,
        duplicate_dong_count=dup_count,
        duplicate_rate=round(dup_count / raw_count, 4) if raw_count else 0.0,
        total_population=int(working["population"].sum()),
        notes=[
            "행정동 코드 10자리 표준화 적용",
            "주민등록 기준 인구(체류인구·야간영업시간 미반영 한계 존재)",
        ],
    )
    return working.reset_index(drop=True), report
