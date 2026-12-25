"""Phase 1 automated tests: brand classification, FP/FN audit, API error handling, validation."""

from __future__ import annotations

import pandas as pd
import pytest

from geoaccess.models import Brand, DataMode
from geoaccess.phase1_data.brand_classifier import (
    audit_brand_classifier,
    classify_brand,
    is_highway_rest_area,
)
from geoaccess.phase1_data.mois_population import (
    MOISAPIError,
    MOISPopulationClient,
    clean_and_audit_population,
    normalize_mois_dataframe,
)
from geoaccess.phase1_data.semas_client import (
    KakaoGeocoder,
    SEMASAPIError,
    SEMASStoreClient,
    normalize_semas_dataframe,
)
from geoaccess.phase1_data.validation import clean_and_validate_stores


def test_brand_classifier_handles_variants_and_blocks_false_positives() -> None:
    assert classify_brand("CU역삼중앙점", "편의점") == Brand.CU
    assert classify_brand("씨유 강남테헤란점", "체인화 편의점") == Brand.CU
    assert classify_brand("GS25 해운대점", "편의점") == Brand.GS25
    assert classify_brand("지에스25 정자점", "편의점") == Brand.GS25
    assert classify_brand("7-ELEVEN 명동점", "편의점") == Brand.SEVEN_ELEVEN
    assert classify_brand("emart24 성수점", "편의점") == Brand.EMART24

    # False positive guards
    assert classify_brand("CU헤어살롱", "미용실") == Brand.OTHER
    assert classify_brand("CUCINA 레스토랑", "양식") == Brand.OTHER
    assert classify_brand("GS칼텍스 주유소", "주유소") == Brand.OTHER
    assert classify_brand("GS더프레시 서교점", "슈퍼마켓") == Brand.OTHER
    assert classify_brand("이마트 트레이더스", "대형마트") == Brand.OTHER
    assert classify_brand("이마트 노브랜드", "슈퍼마켓") == Brand.OTHER
    assert classify_brand("세븐틴 노래방", "노래방") == Brand.OTHER
    assert classify_brand("복내 농협 하나로마트", "슈퍼마켓") == Brand.OTHER


def test_brand_audit_benchmark_achieves_zero_fp_and_fn() -> None:
    metrics = audit_brand_classifier()
    assert metrics.false_positives == 0
    assert metrics.false_negatives == 0
    assert metrics.precision == 1.0
    assert metrics.recall == 1.0
    assert metrics.f1 == 1.0


def test_highway_rest_area_detection() -> None:
    assert is_highway_rest_area("GS25 보성녹차휴게소(상)점", "남해고속도로")
    assert not is_highway_rest_area("GS25 역삼역점", "서울 강남구 테헤란로 123")


def test_api_clients_fail_cleanly_without_keys() -> None:
    with pytest.raises(SEMASAPIError):
        SEMASStoreClient(api_key=None).fetch_convenience_stores()
    with pytest.raises(MOISAPIError):
        MOISPopulationClient(api_key=None).fetch_population()
    assert KakaoGeocoder(rest_api_key=None).geocode_store("CU 역삼점") is None


def test_store_validation_handles_missing_swapped_invalid_and_duplicates() -> None:
    raw = pd.DataFrame(
        [
            # Valid CU store
            {"store_id": "S1", "store_name": "CU 역삼1호점", "industry_name": "편의점", "lon": 127.0365, "lat": 37.5005},
            # Near-exact duplicate of S1 (within 5m)
            {"store_id": "S2", "store_name": "CU 역삼1호점", "industry_name": "편의점", "lon": 127.03651, "lat": 37.50051},
            # Swapped lat/lon GS25 store (should be auto-fixed!)
            {"store_id": "S3", "store_name": "GS25 서교점", "industry_name": "편의점", "lon": 37.5555, "lat": 126.9235},
            # Missing coordinates
            {"store_id": "S4", "store_name": "CU 누락점", "industry_name": "편의점", "lon": None, "lat": None},
            # Out of Korea coordinate
            {"store_id": "S5", "store_name": "세븐일레븐 오류점", "industry_name": "편의점", "lon": 0.0, "lat": 0.0},
            # Non-4-brand false positive
            {"store_id": "S6", "store_name": "GS칼텍스 주유소", "industry_name": "주유소", "lon": 127.037, "lat": 37.501},
        ]
    )
    norm = normalize_semas_dataframe(raw)
    clean, report = clean_and_validate_stores(
        raw_df=norm,
        source="unit_test",
        data_mode=DataMode.DEMO_SYNTHETIC,
        reference_date="2026-10",
    )
    assert report.raw_count == 6
    assert report.major_four_raw_count == 5
    assert report.missing_coord_count == 1
    assert report.swapped_coord_fixed_count == 1
    assert report.invalid_coord_count == 1
    assert report.duplicate_removed_count == 1
    assert report.clean_count == 2
    # Verify S3 was swapped back properly
    s3 = clean[clean["store_id"] == "S3"].iloc[0]
    assert 126.9 < s3["lon"] < 127.0
    assert 37.5 < s3["lat"] < 37.6


def test_mois_population_cleaning_and_deduplication() -> None:
    raw = pd.DataFrame(
        [
            {"행정기관코드": "1168064000", "행정기관": "역삼1동", "총인구수": "36,200"},
            {"행정기관코드": "1168064000", "행정기관": "역삼1동", "총인구수": "36,200"},  # dup
            {"행정기관코드": "1144066000", "행정기관": "서교동", "총인구수": None},  # missing
        ]
    )
    norm = normalize_mois_dataframe(raw)
    clean, report = clean_and_audit_population(
        norm, source="unit_test", data_mode=DataMode.DEMO_SYNTHETIC, reference_date="2026-10"
    )
    assert len(clean) == 1
    assert report.missing_population_count == 1
    assert report.duplicate_dong_count == 1
    assert report.total_population == 36200
