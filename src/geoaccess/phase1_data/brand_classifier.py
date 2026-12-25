"""Four-major convenience store brand classifier with FP/FN audit tooling.

Target brands:
- CU (씨유, BGF리테일 CU)
- GS25 (지에스25, GS 25)
- 세븐일레븐 (7-ELEVEN, 7ELEVEN, 세븐일레븐코리아)
- 이마트24 (emart24, E-MART24, 이마트 24)

Carefully guards against frequent false positives in SEMAS data such as:
- GS칼텍스, GS더프레시, GS수퍼마켓
- CU헤어, CUCINA, FOCUS, ACU
- 세븐틴, 세븐PC방, 세븐당구장
- 이마트, 이마트 트레이더스, 이마트 노브랜드, 이마트 에브리데이
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from geoaccess.models import Brand, BrandAuditMetrics

# Explicit non-convenience-store business exclusion keywords (when industry code is noisy)
_NON_CVS_EXCLUDE_RE = re.compile(
    r"(헤어|미용|살롱|네일|노래방|pc방|피씨방|당구|주유소|칼텍스|더프레시|수퍼마켓|슈퍼마켓|"
    r"트레이더스|노브랜드|에브리데이|치킨|카페|커피|이탈리안|식당|부동산|약국|세탁|모텔|호텔|의원)",
    re.IGNORECASE,
)

# Brand regex patterns (applied after normalizing whitespace)
_CU_RE = re.compile(
    r"(?:^|[\s(\[\-_/])(?:cu|씨유)(?:$|[\s()\[\]\-_/]|편의점|점|[가-힣0-9]{1,8}점)",
    re.IGNORECASE,
)
_CU_PREFIX_RE = re.compile(r"^(?:cu|씨유)(?:[가-힣0-9a-z]|$)", re.IGNORECASE)
_CU_NON_CVS_WORDS_RE = re.compile(
    r"\b(?:cucina|cup|cut|cute|cure|cube|custom|culture|current|focus|acuity|cuprum|cuore)\b",
    re.IGNORECASE,
)

_GS25_RE = re.compile(r"(?:gs\s*25|지에스\s*25|지\s*에스\s*이십오)", re.IGNORECASE)
_SEVEN_RE = re.compile(
    r"(?:세븐\s*일레븐|7[\s\-_]*eleven|seven[\s\-_]*eleven)", re.IGNORECASE
)
_EMART24_RE = re.compile(
    r"(?:이마트\s*24|e[\s\-]*mart\s*24|emart\s*24)", re.IGNORECASE
)

_HIGHWAY_REST_AREA_RE = re.compile(
    r"(?:휴게소|고속도로|졸음쉼터|\(상\)|\(하\)|상행|하행|서울방향|부산방향|인천방향|광주방향)",
    re.IGNORECASE,
)

# Industry codes in SEMAS corresponding to convenience stores
CONVENIENCE_INDUSTRY_KEYWORDS = ("편의점", "체인화 편의점", "G20405", "D03A01")


def normalize_store_name(name: str | None) -> str:
    if not name:
        return ""
    cleaned = re.sub(r"\s+", " ", str(name)).strip()
    return cleaned


def is_highway_rest_area(store_name: str | None, address: str | None = None) -> bool:
    """Detect convenience stores located inside expressway rest areas."""
    text = f"{normalize_store_name(store_name)} {normalize_store_name(address)}"
    return bool(_HIGHWAY_REST_AREA_RE.search(text))


def classify_brand(
    store_name: str | None,
    industry_name: str | None = None,
) -> Brand:
    """Classify a raw store record into one of the 4 major brands or OTHER.

    Args:
        store_name: Raw store name (e.g. 'CU역삼중앙점', 'GS25 강남역점').
        industry_name: Optional industry label or code from SEMAS (e.g. '편의점', 'G20405').
    """
    name = normalize_store_name(store_name)
    if not name:
        return Brand.OTHER

    industry = normalize_store_name(industry_name)
    industry_is_cvs = any(k.lower() in industry.lower() for k in CONVENIENCE_INDUSTRY_KEYWORDS)

    # Guard against obvious non-CVS businesses unless explicitly branded as one of the 4 CVS chains
    if _NON_CVS_EXCLUDE_RE.search(name) and not (
        _GS25_RE.search(name) or _SEVEN_RE.search(name) or _EMART24_RE.search(name)
    ):
        return Brand.OTHER

    # 1. GS25 (most unambiguous)
    if _GS25_RE.search(name):
        return Brand.GS25

    # 2. 세븐일레븐
    if _SEVEN_RE.search(name):
        return Brand.SEVEN_ELEVEN

    # 3. 이마트24 (strictly requires '24' so 이마트/이마트 트레이더스/이마트 에브리데이 are excluded)
    if _EMART24_RE.search(name):
        return Brand.EMART24

    # 4. CU (most prone to false positives in English words like CUCINA, FOCUS, CUT)
    if _CU_NON_CVS_WORDS_RE.search(name):
        return Brand.OTHER

    # Handle "CU역삼점" (Latin CU directly followed by Korean) or "씨유 강남점" or "BGF리테일 CU ..."
    if re.search(r"(?:^|[\s(\[\-_/])cu[가-힣]", name, re.IGNORECASE):
        return Brand.CU
    if re.search(r"(?:^|[\s(\[\-_/])씨유(?:$|[\s)\]\-_/]|[가-힣0-9])", name):
        return Brand.CU
    if _CU_RE.search(name):
        # If exact token "CU" appears with no Korean branch suffix, require CVS context or standalone CU
        if industry and not industry_is_cvs and not re.search(r"(편의점|점$|점\s|bgf)", name, re.IGNORECASE):
            return Brand.OTHER
        return Brand.CU
    if industry_is_cvs and _CU_PREFIX_RE.search(name) and not re.match(r"^cu[a-z]{2,}", name, re.IGNORECASE):
        return Brand.CU

    return Brand.OTHER


@dataclass(frozen=True)
class LabeledStoreSample:
    store_name: str
    industry_name: str
    expected_brand: Brand


# Curated audit benchmark covering realistic SEMAS edge cases (FPs and FNs)
DEFAULT_BRAND_AUDIT_BENCHMARK: tuple[LabeledStoreSample, ...] = (
    # True Positives (including tricky variants / potential FNs)
    LabeledStoreSample("CU역삼중앙점", "편의점", Brand.CU),
    LabeledStoreSample("씨유 강남테헤란점", "체인화 편의점", Brand.CU),
    LabeledStoreSample("BGF리테일 CU 서교점", "G20405", Brand.CU),
    LabeledStoreSample("CU(강남1호점)", "편의점", Brand.CU),
    LabeledStoreSample("GS25 해운대마린점", "편의점", Brand.GS25),
    LabeledStoreSample("지에스25 정자역점", "체인화 편의점", Brand.GS25),
    LabeledStoreSample("GS 25 보성읍점", "G20405", Brand.GS25),
    LabeledStoreSample("세븐일레븐 명동본점", "편의점", Brand.SEVEN_ELEVEN),
    LabeledStoreSample("7-ELEVEN 서교홍대점", "편의점", Brand.SEVEN_ELEVEN),
    LabeledStoreSample("7ELEVEN코리아 분당점", "G20405", Brand.SEVEN_ELEVEN),
    LabeledStoreSample("이마트24 역삼스타점", "편의점", Brand.EMART24),
    LabeledStoreSample("emart24 R성수점", "편의점", Brand.EMART24),
    LabeledStoreSample("이마트 24 화순읍점", "체인화 편의점", Brand.EMART24),
    # True Negatives (tricky potential FPs)
    LabeledStoreSample("CU헤어살롱", "미용실", Brand.OTHER),
    LabeledStoreSample("CUCINA 이탈리안레스토랑", "양식", Brand.OTHER),
    LabeledStoreSample("FOCUS 커피", "카페", Brand.OTHER),
    LabeledStoreSample("GS칼텍스 강남주유소", "주유소", Brand.OTHER),
    LabeledStoreSample("GS더프레시 서교점", "슈퍼마켓", Brand.OTHER),
    LabeledStoreSample("세븐틴 노래방", "노래방", Brand.OTHER),
    LabeledStoreSample("세븐PC방", "PC방", Brand.OTHER),
    LabeledStoreSample("이마트 트레이더스", "대형마트", Brand.OTHER),
    LabeledStoreSample("이마트 노브랜드 역삼점", "슈퍼마켓", Brand.OTHER),
    LabeledStoreSample("이마트 에브리데이 정자점", "슈퍼마켓", Brand.OTHER),
    LabeledStoreSample("이양 개인편의점", "편의점", Brand.OTHER),
    LabeledStoreSample("복내 농협 하나로마트", "슈퍼마켓", Brand.OTHER),
)


def audit_brand_classifier(
    samples: Iterable[LabeledStoreSample] = DEFAULT_BRAND_AUDIT_BENCHMARK,
) -> BrandAuditMetrics:
    """Evaluate 4-brand identification precision, recall, F1, FP, and FN."""
    tp = fp = fn = tn = 0
    fp_examples: list[dict[str, str]] = []
    fn_examples: list[dict[str, str]] = []
    sample_list = list(samples)

    for s in sample_list:
        predicted = classify_brand(s.store_name, s.industry_name)
        expected_is_major = s.expected_brand != Brand.OTHER
        predicted_is_major = predicted != Brand.OTHER

        if expected_is_major and predicted == s.expected_brand:
            tp += 1
        elif not expected_is_major and not predicted_is_major:
            tn += 1
        elif not expected_is_major and predicted_is_major:
            fp += 1
            fp_examples.append(
                {
                    "store_name": s.store_name,
                    "industry": s.industry_name,
                    "expected": s.expected_brand.value,
                    "predicted": predicted.value,
                }
            )
        else:
            # Either missed major brand (predicted OTHER) or misclassified between major brands
            fn += 1
            if predicted_is_major:
                fp += 1
            fn_examples.append(
                {
                    "store_name": s.store_name,
                    "industry": s.industry_name,
                    "expected": s.expected_brand.value,
                    "predicted": predicted.value,
                }
            )

    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return BrandAuditMetrics(
        total_samples=len(sample_list),
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        true_negatives=tn,
        precision=round(precision, 4),
        recall=round(recall, 4),
        f1=round(f1, 4),
        false_positive_examples=fp_examples,
        false_negative_examples=fn_examples,
    )
