"""Shared domain models and strict real-vs-demo provenance tags."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DataMode(str, Enum):
    REAL = "real"
    DEMO_SYNTHETIC = "demo_synthetic"


class Brand(str, Enum):
    CU = "CU"
    GS25 = "GS25"
    SEVEN_ELEVEN = "세븐일레븐"
    EMART24 = "이마트24"
    OTHER = "기타"


MAJOR_FOUR_BRANDS: tuple[str, ...] = (
    Brand.CU.value,
    Brand.GS25.value,
    Brand.SEVEN_ELEVEN.value,
    Brand.EMART24.value,
)


class StoreQualityReport(BaseModel):
    source: str
    data_mode: DataMode
    reference_date: str
    raw_count: int
    major_four_raw_count: int
    missing_coord_count: int
    missing_coord_rate: float
    geocoded_recovered_count: int = 0
    invalid_coord_count: int
    swapped_coord_fixed_count: int
    duplicate_removed_count: int
    duplicate_rate: float
    highway_rest_area_count: int
    clean_count: int
    brand_counts: dict[str, int] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


class PopulationQualityReport(BaseModel):
    source: str
    data_mode: DataMode
    reference_date: str
    raw_dong_count: int
    missing_population_count: int
    missing_rate: float
    duplicate_dong_count: int
    duplicate_rate: float
    total_population: int
    notes: list[str] = Field(default_factory=list)


class SpatialSourceStatus(BaseModel):
    source_name: str
    available_real: bool
    access_method: str
    reason: str
    fallback_mode: DataMode


class BrandAuditMetrics(BaseModel):
    total_samples: int
    true_positives: int
    false_positives: int
    false_negatives: int
    true_negatives: int
    precision: float
    recall: float
    f1: float
    false_positive_examples: list[dict[str, Any]] = Field(default_factory=list)
    false_negative_examples: list[dict[str, Any]] = Field(default_factory=list)
