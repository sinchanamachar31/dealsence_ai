import re
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

_WORD_RE = re.compile(r"[^\W_]+")
_AGE_RANGE_RE = re.compile(r"(\d+)\s*[-–to]+\s*(\d+)")
_AGE_PLUS_RE = re.compile(r"(\d+)\s*\+")

_AGE_BRACKETS = (
    ("13-17", 13, 17),
    ("18-24", 18, 24),
    ("25-34", 25, 34),
    ("35-44", 35, 44),
    ("45+", 45, 100),
)

_PAN_INDIA_TARGETS = frozenset({"india", "pan india", "nationwide", "all india"})
_UNISEX_TARGETS = frozenset({"all", "any", "unisex", ""})


def _resolve_matching_age_brackets(target_age: str) -> Tuple[str, ...]:
    """Resolves target age text into matching bracket labels once per query."""
    if not target_age:
        return ()
    range_match = _AGE_RANGE_RE.search(target_age)
    if range_match:
        lo, hi = int(range_match.group(1)), int(range_match.group(2))
        if lo > hi:
            lo, hi = hi, lo
        return tuple(
            label for label, b_lo, b_hi in _AGE_BRACKETS if b_lo <= hi and b_hi >= lo
        )

    plus_match = _AGE_PLUS_RE.search(target_age)
    if plus_match:
        lo = int(plus_match.group(1))
        return tuple(label for label, _b_lo, b_hi in _AGE_BRACKETS if b_hi >= lo)

    return tuple(
        label for label, _b_lo, _b_hi in _AGE_BRACKETS if label.rstrip("+") in target_age
    )


def _compute_age_bracket_share(inf_age: Dict[str, Any], target_age: str) -> float:
    """Sums influencer age-bracket proportions overlapping the target age range."""
    labels = _resolve_matching_age_brackets(target_age)
    return sum(float(inf_age.get(label, 0.0) or 0.0) for label in labels)


def prepare_product_matching_context(product_profile: Dict[str, Any]) -> Dict[str, Any]:
    """Pre-parses product profile strings, regexes, and token sets once per request."""
    target_age = (product_profile.get("target_customer_age") or "").strip()
    target_gender = (product_profile.get("target_customer_gender") or "all").lower().strip()
    target_interests = tuple(
        (i_low, frozenset(_WORD_RE.findall(i_low)))
        for i in (product_profile.get("target_customer_interests") or ())
        for i_low in (i.lower(),)
    )

    raw_budget = product_profile.get("budget")
    if raw_budget is None:
        raw_budget = product_profile.get("marketing_budget")
    budget_val = float(raw_budget) if raw_budget is not None else None

    target_loc_raw = product_profile.get("target_location")
    target_loc = (target_loc_raw or "India").lower().strip()
    is_pan_india = target_loc in _PAN_INDIA_TARGETS
    target_loc_tokens: FrozenSet[str] = (
        frozenset() if is_pan_india else frozenset(_WORD_RE.findall(target_loc))
    )

    return {
        "target_age": target_age,
        "age_brackets": _resolve_matching_age_brackets(target_age),
        "target_gender": target_gender,
        "is_unisex": target_gender in _UNISEX_TARGETS,
        "target_interests": target_interests,
        "budget": budget_val,
        "target_loc_raw": target_loc_raw,
        "target_loc": target_loc,
        "is_pan_india": is_pan_india,
        "target_loc_tokens": target_loc_tokens,
    }


def prepare_influencer_matching_context(influencer: Dict[str, Any]) -> Dict[str, Any]:
    """Pre-parses static per-influencer demographics, tokens, location, and cost."""
    inf_age = influencer.get("audience_age")
    inf_gender = influencer.get("audience_gender_distribution")
    norm_gender = (
        {str(k).lower(): float(v) for k, v in inf_gender.items() if v is not None}
        if isinstance(inf_gender, dict)
        else {}
    )
    inf_interests = tuple(
        (i_low, frozenset(_WORD_RE.findall(i_low)))
        for i in (influencer.get("audience_interests") or ())
        for i_low in (i.lower(),)
    )
    all_interest_tokens: FrozenSet[str] = frozenset().union(*(t for _, t in inf_interests)) if inf_interests else frozenset()

    price = influencer.get("estimated_collaboration_price")
    is_estimated = bool(influencer.get("price_is_estimated")) or (price is None)
    followers = int(influencer.get("followers", 10_000) or 10_000)
    tier = influencer.get("follower_tier", "micro")
    er = float(influencer.get("engagement_rate", 3.0) or 3.0)

    if price is not None:
        cost = float(price)
        if is_estimated:
            basis = "Synthetic benchmark estimate (unverified)"
            base_bud_limit = "Collaboration price is estimated (unverified rate card)"
        else:
            basis = "Verified rate card"
            base_bud_limit = None
    else:
        er_factor = max(0.75, er / 3.0)
        if tier == "nano":
            cost = round(followers * 0.50 * er_factor / 100) * 100
        elif tier == "micro":
            cost = round(followers * 0.35 * er_factor / 500) * 500
        elif tier == "macro":
            cost = round(followers * 0.22 * er_factor / 1000) * 1000
        else:
            cost = round(followers * 0.15 * er_factor / 5000) * 5000
        cost = max(1500.0, float(cost))
        basis = f"Estimated industry benchmark for {tier} creator"
        base_bud_limit = "Collaboration price is estimated from follower & engagement benchmarks"

    inf_loc_raw = influencer.get("audience_location")
    inf_loc = (inf_loc_raw or "").lower().strip()
    inf_loc_tokens = frozenset(_WORD_RE.findall(inf_loc)) if inf_loc else frozenset()

    return {
        "inf_age": inf_age,
        "norm_gender": norm_gender,
        "inf_interests": inf_interests,
        "all_interest_tokens": all_interest_tokens,
        "cost": cost,
        "basis": basis,
        "is_estimated": is_estimated,
        "base_bud_limit": base_bud_limit,
        "inf_loc_raw": inf_loc_raw,
        "inf_loc": inf_loc,
        "inf_loc_tokens": inf_loc_tokens,
        "loc_has_india": "india" in inf_loc,
    }


def _evaluate_audience(
    p_ctx: Dict[str, Any],
    i_ctx: Dict[str, Any],
    collect_messages: bool,
    observed_only: bool = False,
    observed_scores: Optional[Dict[str, float]] = None,
) -> Tuple[float, List[str], List[str]]:
    strengths: List[str] = []
    limitations: List[str] = []
    missing_dims = 0

    target_age = p_ctx["target_age"]
    age_brackets = p_ctx["age_brackets"]
    target_gender = p_ctx["target_gender"]
    target_interests = p_ctx["target_interests"]

    inf_age = i_ctx["inf_age"]
    norm_gender = i_ctx["norm_gender"]
    inf_interests = i_ctx["inf_interests"]

    # 1. Age alignment
    if inf_age and target_age:
        age_sum = 0.0
        for label in age_brackets:
            val = inf_age.get(label)
            if val:
                age_sum += val
        age_score = min(100.0, max(15.0, age_sum * 140.0))
        if collect_messages:
            if age_score >= 55.0:
                strengths.append(f"Audience age bracket corresponds to {target_age} target ({round(age_score, 1)}% match)")
            else:
                limitations.append(f"Limited audience share in {target_age} target age bracket")
    elif not inf_age:
        missing_dims += 1
        age_score = 45.0
        if collect_messages:
            limitations.append("Audience age demographic data not disclosed by creator")
    else:
        age_score = 70.0

    # 2. Gender alignment
    if p_ctx["is_unisex"]:
        if norm_gender:
            gender_score = 100.0
        else:
            missing_dims += 1
            gender_score = 55.0
            if collect_messages:
                limitations.append("Audience gender breakdown unavailable")
    elif norm_gender:
        if target_gender in norm_gender:
            share = norm_gender[target_gender]
        elif target_gender == "female" and "male" in norm_gender:
            share = max(0.0, 1.0 - norm_gender["male"])
        elif target_gender == "male" and "female" in norm_gender:
            share = max(0.0, 1.0 - norm_gender["female"])
        else:
            share = None

        if share is not None:
            gender_score = min(100.0, max(15.0, share * 135.0))
            if collect_messages:
                if share >= 0.52:
                    strengths.append(f"Audience gender matches {target_gender} focus ({round(share * 100, 1)}%)")
                else:
                    limitations.append(f"Audience gender skews away from {target_gender} target ({round(share * 100, 1)}%)")
        else:
            gender_score = 45.0
            if collect_messages:
                limitations.append(f"Target gender '{target_gender}' not present in audience breakdown")
    else:
        missing_dims += 1
        gender_score = 45.0
        if collect_messages:
            limitations.append("Audience gender breakdown unavailable")

    # 3. Target customer interests overlap
    if target_interests and inf_interests:
        all_inf_tokens = i_ctx["all_interest_tokens"]
        matched_count = 0
        matched_names: List[str] = []
        for t_int, t_tokens in target_interests:
            hit = not t_tokens.isdisjoint(all_inf_tokens)
            if not hit:
                for i_int, _ in inf_interests:
                    if t_int in i_int or i_int in t_int:
                        hit = True
                        break
            if hit:
                matched_count += 1
                if collect_messages:
                    matched_names.append(re.sub(r"[\s_-]+", " ", t_int).strip())

        overlap_pct = matched_count / len(target_interests)
        interest_score = min(100.0, max(15.0, overlap_pct * 100.0))
        if collect_messages:
            if matched_names:
                strengths.append(f"Audience interests align on: {', '.join(sorted(set(matched_names))[:3])}")
            else:
                limitations.append("Minimal tagged overlap in specific audience interests")
    elif not inf_interests:
        missing_dims += 1
        interest_score = 35.0
        if collect_messages:
            limitations.append("No explicit audience interest tags found on profile")
    else:
        interest_score = 65.0

    if observed_only:
        # Live listings can have partial data. Keep the original 20:20:60 ratio
        # over requested dimensions with direct evidence, without neutral priors.
        parts = {}
        if target_age and inf_age and any(label in inf_age for label in age_brackets):
            parts["age"] = (age_score, 1)
        if not p_ctx["is_unisex"] and target_gender in norm_gender:
            parts["gender"] = (gender_score, 1)
        if target_interests and inf_interests:
            parts["interests"] = (interest_score, 3)
        if not parts:
            raise ValueError("No requested audience data available")
        if observed_scores is not None:
            observed_scores.update({key: round(score, 2) for key, (score, _) in parts.items()})
        score = sum(s*w for s, w in parts.values()) / sum(w for _, w in parts.values())
        return round(score, 1), strengths, limitations

    demographics = (age_score * 0.5) + (gender_score * 0.5)
    final_score = (demographics * 0.40) + (interest_score * 0.60)
    if missing_dims == 1 and final_score > 80.0:
        final_score = 80.0
    elif missing_dims >= 2 and final_score > 62.0:
        final_score = 62.0

    return round(final_score, 1), strengths, limitations


def match_demographics_and_interests(
    product_profile: Dict[str, Any],
    influencer: Dict[str, Any],
    prod_ctx: Optional[Dict[str, Any]] = None,
    inf_ctx: Optional[Dict[str, Any]] = None,
    include_explanations: bool = True,
    observed_only: bool = False,
    observed_scores: Optional[Dict[str, float]] = None,
) -> Tuple[float, List[str], List[str]]:
    """
    Evaluates audience demographic (age, gender) and target interest alignment.
    """
    p_ctx = prod_ctx if prod_ctx is not None else prepare_product_matching_context(product_profile)
    i_ctx = inf_ctx if inf_ctx is not None else prepare_influencer_matching_context(influencer)
    return _evaluate_audience(p_ctx, i_ctx, collect_messages=include_explanations,
                              observed_only=observed_only, observed_scores=observed_scores)


def match_budget_roi(
    product_profile: Dict[str, Any],
    influencer: Dict[str, Any],
    strict_budget: bool = False,
    prod_ctx: Optional[Dict[str, Any]] = None,
    inf_ctx: Optional[Dict[str, Any]] = None,
    include_explanations: bool = True,
) -> Tuple[float, float, str, List[str], List[str]]:
    """
    Evaluates budget compatibility and commercial ROI potential.
    """
    p_ctx = prod_ctx if prod_ctx is not None else prepare_product_matching_context(product_profile)
    i_ctx = inf_ctx if inf_ctx is not None else prepare_influencer_matching_context(influencer)

    cost = i_ctx["cost"]
    basis = i_ctx["basis"]
    is_estimated = i_ctx["is_estimated"]
    budget = p_ctx["budget"]

    if not include_explanations:
        if budget is None:
            return 55.0, cost, basis, [], []
        if cost <= budget:
            ratio = cost / budget
            if 0.25 <= ratio <= 0.85:
                budget_score = 92.0 + min(8.0, (0.85 - ratio) * 13.33)
            elif ratio < 0.25:
                budget_score = 84.0 + (ratio / 0.25) * 8.0
            else:
                budget_score = 86.0 + ((1.0 - ratio) / 0.15) * 6.0
            if is_estimated and budget_score > 88.0:
                budget_score = 88.0
            return round(budget_score, 1), cost, basis, [], []
        if strict_budget:
            return 0.0, cost, basis, [], []
        overrun = (cost - budget) / budget
        return round(max(10.0, 75.0 - (overrun * 75.0)), 1), cost, basis, [], []

    strengths: List[str] = []
    limitations: List[str] = []
    if i_ctx["base_bud_limit"]:
        limitations.append(i_ctx["base_bud_limit"])

    if budget is None:
        limitations.append("Campaign budget not specified; neutral budget baseline applied")
        return 55.0, cost, basis, strengths, limitations

    if cost <= budget:
        ratio = cost / budget
        if 0.25 <= ratio <= 0.85:
            budget_score = 92.0 + min(8.0, (0.85 - ratio) * 13.33)
        elif ratio < 0.25:
            budget_score = 84.0 + (ratio / 0.25) * 8.0
        else:
            budget_score = 86.0 + ((1.0 - ratio) / 0.15) * 6.0

        if is_estimated:
            budget_score = min(budget_score, 88.0)

        prefix = "Est. " if is_estimated else ""
        strengths.append(f"Within budget: {prefix}₹{cost:,.0f} vs ₹{budget:,.0f} budget")
    else:
        overrun = (cost - budget) / budget
        if strict_budget:
            budget_score = 0.0
            limitations.append(f"Exceeds strict budget constraint by {round(overrun * 100, 1)}%")
        else:
            budget_score = max(10.0, 75.0 - (overrun * 75.0))
            limitations.append(f"Estimated cost (₹{cost:,.0f}) exceeds campaign budget by {round(overrun * 100, 1)}%")

    return round(budget_score, 1), cost, basis, strengths, limitations


def match_location(
    product_profile: Dict[str, Any],
    influencer: Dict[str, Any],
    prod_ctx: Optional[Dict[str, Any]] = None,
    inf_ctx: Optional[Dict[str, Any]] = None,
    include_explanations: bool = True,
) -> Tuple[float, List[str], List[str]]:
    """Evaluates geographical relevance."""
    p_ctx = prod_ctx if prod_ctx is not None else prepare_product_matching_context(product_profile)
    i_ctx = inf_ctx if inf_ctx is not None else prepare_influencer_matching_context(influencer)

    inf_loc = i_ctx["inf_loc"]
    inf_loc_raw = i_ctx["inf_loc_raw"]

    if not inf_loc:
        return (
            45.0,
            [],
            ["Creator location not disclosed; neutral baseline applied"] if include_explanations else [],
        )

    if p_ctx["is_pan_india"]:
        if i_ctx["loc_has_india"]:
            return (
                95.0,
                [f"Matches nationwide Indian audience ({inf_loc_raw})"] if include_explanations else [],
                [],
            )
        return (
            70.0,
            [],
            ["Audience location primarily outside India"] if include_explanations else [],
        )

    if not p_ctx["target_loc_tokens"].isdisjoint(i_ctx["inf_loc_tokens"]):
        return (
            100.0,
            [f"Direct geographical proximity to target region ({inf_loc_raw})"] if include_explanations else [],
            [],
        )

    if i_ctx["loc_has_india"]:
        return (
            65.0,
            [],
            [f"Creator based in {inf_loc_raw}, differing from regional target {p_ctx['target_loc_raw']}"] if include_explanations else [],
        )

    return (
        35.0,
        [],
        [f"Audience location ({inf_loc_raw}) outside target region"] if include_explanations else [],
    )
