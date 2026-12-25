"""Basemap tile proxy & EPSG:5181->EPSG:3857 reprojector for Korean map providers.

Provides zero-API-key basemap endpoints for MapLibre GL JS:
- Naver Map (EPSG:3857 XYZ proxy with automatic style version resolution)
- Daum / Kakao Map (real-time EPSG:5181 -> EPSG:3857 tile reprojection with LRU caching)
"""

from __future__ import annotations

import io
import math
import time
from functools import lru_cache

import numpy as np
import requests
from PIL import Image
from pyproj import Transformer

_SESSION = requests.Session()
_NAVER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://map.naver.com/",
}
_KAKAO_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://map.kakao.com/",
}

# EPSG:3857 (Web Mercator) <-> EPSG:5181 (Kakao/Daum TM Korea Central Belt)
_TO_5181 = Transformer.from_crs("EPSG:3857", "EPSG:5181", always_xy=True)

# Web Mercator constants
_WORLD_HALF_EXTENT_3857 = 20037508.342789244
_KAKAO_ORIGIN_X = -30000.0
_KAKAO_ORIGIN_Y = -60000.0
_KAKAO_TILE_PX = 256
_KAKAO_DEFAULT_VERSION = "2212ejo"

# Cached Naver style version
_naver_version_cache: tuple[str, float] = ("1797593540", 0.0)


def get_naver_basic_version() -> str:
    """Resolve current Naver Map basic tile version from public style JSON (cached 1h)."""
    global _naver_version_cache
    version, fetched_at = _naver_version_cache
    now = time.time()
    if now - fetched_at < 3600.0 and fetched_at > 0:
        return version
    try:
        resp = _SESSION.get(
            "https://map.pstatic.net/nrb/styles/basic.json",
            headers=_NAVER_HEADERS,
            timeout=5.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            resolved = str(data.get("version") or version)
            _naver_version_cache = (resolved, now)
            return resolved
    except Exception:
        pass
    _naver_version_cache = (version, now)
    return version


@lru_cache(maxsize=1024)
def fetch_naver_tile(z: int, x: int, y: int) -> tuple[bytes, str] | None:
    """Fetch a single Naver Map XYZ tile (Web Mercator EPSG:3857)."""
    if z < 0 or z > 20:
        return None
    version = get_naver_basic_version()
    url = f"https://map.pstatic.net/nrb/styles/basic/{version}/{z}/{x}/{y}.jpg"
    try:
        resp = _SESSION.get(url, headers=_NAVER_HEADERS, timeout=6.0)
        if resp.status_code == 200 and len(resp.content) > 100:
            return resp.content, resp.headers.get("content-type", "image/jpeg")
    except requests.RequestException:
        return None
    return None


def xyz_to_3857_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Return (minx, miny, maxx, maxy) in EPSG:3857 for a Web Mercator XYZ tile."""
    n = 2**z
    tile_span = (2.0 * _WORLD_HALF_EXTENT_3857) / n
    minx = -_WORLD_HALF_EXTENT_3857 + x * tile_span
    maxx = minx + tile_span
    maxy = _WORLD_HALF_EXTENT_3857 - y * tile_span
    miny = maxy - tile_span
    return minx, miny, maxx, maxy


def select_kakao_level_for_3857_zoom(z: int, center_lat_deg: float = 36.5) -> int:
    """Pick the Kakao zoom level L (1..14) whose meters/pixel best matches Web Mercator z."""
    res_3857 = (2.0 * _WORLD_HALF_EXTENT_3857) / (256.0 * (2**z))
    ground_res_m = res_3857 * math.cos(math.radians(center_lat_deg))
    # Kakao resolution at level L is 2^(L - 3) meters/pixel (L=1 -> 0.25m ... L=14 -> 2048m)
    level_float = math.log2(max(ground_res_m, 0.25)) + 3.0
    level = int(round(level_float))
    return max(1, min(14, level))


@lru_cache(maxsize=2048)
def _fetch_raw_kakao_tile(level: int, ty: int, tx: int) -> np.ndarray | None:
    """Fetch a single raw 256x256 Kakao/Daum EPSG:5181 tile as an RGB numpy array."""
    subdomain = abs(tx + ty) % 4
    url = f"https://map{subdomain}.daumcdn.net/map_2d/{_KAKAO_DEFAULT_VERSION}/L{level}/{ty}/{tx}.png"
    try:
        resp = _SESSION.get(url, headers=_KAKAO_HEADERS, timeout=6.0)
        if resp.status_code != 200 or len(resp.content) < 200:
            return None
        img = Image.open(io.BytesIO(resp.content)).convert("RGB")
        if img.size != (_KAKAO_TILE_PX, _KAKAO_TILE_PX):
            img = img.resize((_KAKAO_TILE_PX, _KAKAO_TILE_PX), Image.Resampling.BILINEAR)
        return np.asarray(img, dtype=np.uint8)
    except Exception:
        return None


@lru_cache(maxsize=1024)
def render_kakao_tile_3857(z: int, x: int, y: int) -> bytes:
    """Reproject Daum/Kakao EPSG:5181 tiles into an aligned 256x256 EPSG:3857 PNG tile."""
    minx, miny, maxx, maxy = xyz_to_3857_bounds(z, x, y)

    # Approximate center latitude from Mercator y
    mid_y = 0.5 * (miny + maxy)
    center_lat = math.degrees(2.0 * math.atan(math.exp(mid_y / 6378137.0)) - math.pi / 2.0)
    level = select_kakao_level_for_3857_zoom(z, center_lat)
    res_k = float(2 ** (level - 3))
    tile_span_k = _KAKAO_TILE_PX * res_k

    # Build a 17x17 control grid in EPSG:3857, project to EPSG:5181, then bilinearly interpolate to 256x256
    g_n = 17
    gx = np.linspace(minx, maxx, g_n)
    gy = np.linspace(maxy, miny, g_n)  # Top-to-bottom pixel row order
    gxx, gyy = np.meshgrid(gx, gy)
    kx_ctrl, ky_ctrl = _TO_5181.transform(gxx, gyy)

    # Interpolate 17x17 -> 256x256 cleanly using PIL float resize
    kx_full = np.asarray(
        Image.fromarray(kx_ctrl.astype(np.float32), mode="F").resize((256, 256), Image.Resampling.BILINEAR),
        dtype=np.float64,
    )
    ky_full = np.asarray(
        Image.fromarray(ky_ctrl.astype(np.float32), mode="F").resize((256, 256), Image.Resampling.BILINEAR),
        dtype=np.float64,
    )

    # Continuous Kakao tile coordinates (origin is bottom-left: y increases northward)
    fx = (kx_full - _KAKAO_ORIGIN_X) / tile_span_k
    fy = (ky_full - _KAKAO_ORIGIN_Y) / tile_span_k

    tx_min = int(math.floor(float(np.min(fx))))
    tx_max = int(math.floor(float(np.max(fx))))
    ty_min = int(math.floor(float(np.min(fy))))
    ty_max = int(math.floor(float(np.max(fy))))

    # Guard against out-of-Korea huge tile spans at very low global zoom levels
    if (tx_max - tx_min + 1) * (ty_max - ty_min + 1) > 16:
        blank = Image.new("RGB", (256, 256), (229, 236, 246))
        buf = io.BytesIO()
        blank.save(buf, format="PNG")
        return buf.getvalue()

    cols = tx_max - tx_min + 1
    rows = ty_max - ty_min + 1
    mosaic = np.full((rows * _KAKAO_TILE_PX, cols * _KAKAO_TILE_PX, 3), 235, dtype=np.uint8)

    for ty in range(ty_min, ty_max + 1):
        for tx in range(tx_min, tx_max + 1):
            arr = _fetch_raw_kakao_tile(level, ty, tx)
            if arr is None:
                continue
            c_idx = tx - tx_min
            # Higher ty is further north -> nearer the top of the mosaic
            r_idx = ty_max - ty
            mosaic[
                r_idx * _KAKAO_TILE_PX : (r_idx + 1) * _KAKAO_TILE_PX,
                c_idx * _KAKAO_TILE_PX : (c_idx + 1) * _KAKAO_TILE_PX,
            ] = arr

    # Map every output pixel (kx_full, ky_full) to mosaic pixel indices
    px = np.clip(((fx - tx_min) * _KAKAO_TILE_PX).astype(np.int32), 0, cols * _KAKAO_TILE_PX - 1)
    py = np.clip((((ty_max + 1) - fy) * _KAKAO_TILE_PX).astype(np.int32), 0, rows * _KAKAO_TILE_PX - 1)

    out_rgb = mosaic[py, px]
    buf = io.BytesIO()
    Image.fromarray(out_rgb, mode="RGB").save(buf, format="PNG", optimize=False)
    return buf.getvalue()
