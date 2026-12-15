"""Provenance-aware audience targeting and commercial compatibility."""

from __future__ import annotations

import re
from typing import Any

from backend.services.feature_adapter import nonnegative_number, string_items, valid_distribution
from ai_engine.preprocessing.product_preprocessing import normalize_interest_tag

_AGE_RANGE = re.compile(r"(\d{1,3})\s*(?:[-\u2013\u2014]|to)\s*(\d{1,3})", re.IGNORECASE)
_AGE_PLUS = re.compile(r"(\d{1,3})\s*\+")
_GENERIC_INTERESTS = {"general", "product", "products", "content", "lifestyle", "shopping"}
_LOCATION_ALIASES = {"pan india": "india", "all india": "india"}
_GENDER_ALIASES = {"men": "male", "women": "female", "nonbinary": "non-binary"}
_DIMENSION_FIELDS = {
    "age": "audience_age",
    "gender": "audience_gender_distribution",
    "interests": "audience_interests",
    "location": "audience_location",
}


def _age_bounds(value: str) -> tuple[int, int] | None:
    range_match = _AGE_RANGE.fullmatch(value)
    if range_match:
        low, high = map(int, range_match.groups())
        return (low, high) if 0 <= low <= high <= 120 else None
    plus = _AGE_PLUS.fullmatch(value)
    if plus and int(plus[1]) <= 120:
        return int(plus[1]), 120
    return None


def _share(value: Any) -> dict[str, float]:
    shares = valid_distribution(value)
    if not shares:
        return {}
    return {key.casefold(): 100 * number / sum(shares.values()) for key, number in shares.items()}


def _interest_set(value: Any) -> set[str]:
    return {tag for item in string_items(value) if (tag := normalize_interest_tag(item))
            and tag not in _GENERIC_INTERESTS}


def _labels(value: str) -> tuple[str, ...]:
    return tuple(" ".join(part.casefold().split()) for part in value.split(",") if part.strip())


def _location_share(raw: Any, target: str) -> float | None:
    locations = _share(raw) if isinstance(raw, dict) else {}
    if not locations and isinstance(raw, str) and raw.strip():
        # A profile label is a location descriptor. Its share is unknown.
        return None
    if not locations:
        return None
    target = _LOCATION_ALIASES.get(target, target)
    wanted = _labels(target)
    if not wanted:
        return None
    return sum(share for place, share in locations.items() if _labels(place) == wanted or
               (len(wanted) == 1 and len(_labels(place)) > 1 and _labels(place)[-1:] == wanted))


def _observed(influencer: dict, field: str) -> bool:
    item = (influencer.get("feature_fields") or {}).get(field)
    return bool(isinstance(item, dict) and item.get("available") is True
                and item.get("observed") is True and item.get("status") == "observed")


def _currency(value: Any) -> str | None:
    return value.strip().upper() if isinstance(value, str) and re.fullmatch(
        r"[A-Za-z]{3}", value.strip()
    ) else None


def prepare_product_matching_context(product_profile: dict) -> dict:
    raw_budget = product_profile.get("budget")
    if raw_budget is None:
        raw_budget = product_profile.get("marketing_budget")
    gender = str(product_profile.get("target_customer_gender") or "").strip().casefold()
    return {
        "target_age": str(product_profile.get("target_customer_age") or "").strip(),
        "target_gender": _GENDER_ALIASES.get(gender, gender),
        "target_interests": _interest_set(product_profile.get("target_customer_interests")),
        "target_loc": str(product_profile.get("target_location") or "").strip().casefold(),
        "budget": nonnegative_number(raw_budget),
        "invalid_budget": raw_budget is not None and nonnegative_number(raw_budget) is None,
        # The existing workspace budget input is denominated in INR.
        "budget_currency": _currency(product_profile.get("budget_currency", "INR")),
    }


def prepare_influencer_matching_context(influencer: dict) -> dict:
    gender = _share(influencer.get("audience_gender_distribution"))
    return {
        "age": _share(influencer.get("audience_age")),
        "gender": {_GENDER_ALIASES.get(key, key): part for key, part in gender.items()},
        "interests": _interest_set(influencer.get("audience_interests")),
        "location": influencer.get("audience_location_breakdown") or influencer.get("audience_location"),
        "observed": {key for key, field in _DIMENSION_FIELDS.items() if _observed(influencer, field)},
        "cost": _fee(influencer)[0],
    }


def _age_share(distribution: dict, target: str) -> float | None:
    target_bounds = _age_bounds(target)
    if not distribution or target_bounds is None:
        return None
    low, high = target_bounds
    score = 0.0
    for label, share in distribution.items():
        bounds = _age_bounds(label)
        if bounds is None:
            return None
        start, end = bounds
        overlap = max(0, min(end, high) - max(start, low) + 1)
        score += share * overlap / (end - start + 1)
    return score


def evaluate_observed_audience_fit(
    product_profile: dict,
    influencer: dict,
    *,
    baseline_score: float,
    prod_ctx: dict | None = None,
    inf_ctx: dict | None = None,
) -> tuple[float, dict]:
    """Use requested observed dimensions, with explicit discovery coverage."""
    product = prod_ctx if prod_ctx is not None else prepare_product_matching_context(product_profile)
    candidate = inf_ctx if inf_ctx is not None else prepare_influencer_matching_context(influencer)
    gender = product["target_gender"]
    requested = {
        "age": bool(product["target_age"]),
        "gender": gender not in {"", "all", "any", "unisex"},
        "interests": bool(product["target_interests"]),
        "location": bool(product["target_loc"]),
    }
    scores = {}
    for name, active in requested.items():
        if not active or name not in candidate["observed"]:
            continue
        if name == "age":
            score = _age_share(candidate["age"], product["target_age"])
        elif name == "gender":
            score = candidate["gender"].get(gender)
        elif name == "interests":
            target = product["target_interests"]
            score = 100 * len(target & candidate["interests"]) / len(target) if candidate["interests"] else None
        else:
            score = _location_share(candidate["location"], product["target_loc"])
        if score is not None:
            scores[name] = round(score, 2)

    demographic_scores = [score for name, score in scores.items() if name != "location"]
    demographic = round(sum(demographic_scores) / len(demographic_scores), 2) if demographic_scores else None
    location = scores.get("location")
    used = list(scores)
    missing = [key for key, active in requested.items() if active and key not in scores]
    coverage = len(used) / (len(used) + len(missing)) if used or missing else None
    score = round(sum(scores.values()) / len(scores), 2) if scores else round(baseline_score, 2)
    return score, {
        "mode": "targeted" if used else "category_reach",
        "used_fields": used,
        "missing_fields": missing,
        "coverage": coverage,
        "dimension_scores": scores,
        "demographics_and_interests_score": demographic,
        "location_score": location,
        "fallback_baseline_score": round(baseline_score, 2),
        "score": score,
    }


def _fee(influencer: dict) -> tuple[float | None, str, str | None]:
    quote = influencer.get("recommended_fee")
    estimate = influencer.get("estimated_collaboration_price")
    status = influencer.get("quoted_fee_status")
    if status == "quoted" and influencer.get("price_is_estimated") is not True:
        value, basis = quote, "quoted"
    elif estimate is not None:
        value, basis = estimate, "estimated"
    else:
        value, basis = quote, "invalid" if quote is not None else "missing"
    fee = nonnegative_number(value)
    if fee is None or basis == "invalid":
        return None, "invalid" if value is not None or status == "quoted" else "missing", None
    return fee, basis, _currency(influencer.get("fee_currency"))


def evaluate_budget_fit(product_profile: dict, influencer: dict, *, prod_ctx: dict | None = None) -> dict:
    product = prod_ctx if prod_ctx is not None else prepare_product_matching_context(product_profile)
    budget = product["budget"]
    fee, basis, currency = _fee(influencer)
    status = basis
    score = remaining = within = None
    if fee is not None:
        if product["invalid_budget"]:
            status = "invalid_budget"
        elif budget is None:
            status = "budget_unspecified"
        elif currency is None or currency != product["budget_currency"]:
            status = "currency_unavailable" if currency is None else "currency_mismatch"
        else:
            remaining = round(budget - fee, 2)
            within = fee <= budget
            status = "exact" if fee == budget else ("within" if within else "over")
            score = 100.0 if within else round(100 * budget / fee, 2)
    return {
        "status": status,
        "within_budget": within,
        "remaining": remaining,
        "basis": basis,
        "quoted_fee_status": basis,
        "price_is_estimated": basis == "estimated",
        "strict_eligible": basis == "quoted" and within is True,
        "score": score,
        "budget": budget,
        "budget_currency": product["budget_currency"],
        "fee_currency": currency,
        "fee": fee,
    }


def match_budget_roi(
    product_profile: dict, influencer: dict, strict_budget: bool = False, *,
    prod_ctx: dict | None = None, inf_ctx: dict | None = None, include_explanations: bool = True,
) -> tuple:
    result = evaluate_budget_fit(product_profile, influencer, prod_ctx=prod_ctx)
    score = result["score"] if result["score"] is not None else 50.0
    if strict_budget and not result["strict_eligible"]:
        score = 0.0
    limits = []
    if include_explanations and (result["status"] not in {"exact", "within"} or result["price_is_estimated"]):
        limits.append(f'Budget evidence: {result["status"].replace("_", " ")} ({result["basis"]})')
    comparable_fee = result["fee"] if result["fee_currency"] == result["budget_currency"] else None
    return score, comparable_fee, result["basis"], [], limits


def match_demographics_and_interests(
    product_profile: dict, influencer: dict, *, prod_ctx: dict | None = None,
    inf_ctx: dict | None = None, include_explanations: bool = True, observed_only: bool = True,
    observed_scores: dict | None = None,
) -> tuple:
    _, evidence = evaluate_observed_audience_fit(
        product_profile, influencer, baseline_score=50, prod_ctx=prod_ctx, inf_ctx=inf_ctx,
    )
    if observed_scores is not None:
        observed_scores.update({k: v for k, v in evidence["dimension_scores"].items() if k != "location"})
    score = evidence["demographics_and_interests_score"]
    limits = [f"No observed audience evidence for {key}" for key in evidence["missing_fields"] if key != "location"]
    return 50.0 if score is None else score, [], limits if include_explanations else []


def match_location(
    product_profile: dict, influencer: dict, *, prod_ctx: dict | None = None,
    inf_ctx: dict | None = None, include_explanations: bool = True,
) -> tuple:
    _, evidence = evaluate_observed_audience_fit(
        product_profile, influencer, baseline_score=50, prod_ctx=prod_ctx, inf_ctx=inf_ctx,
    )
    score = evidence["location_score"]
    limits = ["No observed audience location evidence"] if "location" in evidence["missing_fields"] else []
    return 50.0 if score is None else score, [], limits if include_explanations else []
