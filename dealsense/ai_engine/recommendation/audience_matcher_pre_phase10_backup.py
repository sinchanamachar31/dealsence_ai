import re
from typing import Dict, Any, Tuple, List, Optional


_AGE_BRACKETS = [
    ("13-17", 13, 17),
    ("18-24", 18, 24),
    ("25-34", 25, 34),
    ("35-44", 35, 44),
    ("45+", 45, 100),
]


def _compute_age_bracket_share(inf_age: Dict[str, Any], target_age: str) -> float:
    """Sums influencer age-bracket proportions overlapping the target age range."""
    range_match = re.search(r"(\d+)\s*[-–to]+\s*(\d+)", target_age)
    plus_match = re.search(r"(\d+)\s*\+", target_age)

    if range_match:
        lo, hi = int(range_match.group(1)), int(range_match.group(2))
        if lo > hi:
            lo, hi = hi, lo
        return sum(
            float(inf_age.get(label, 0.0) or 0.0)
            for label, b_lo, b_hi in _AGE_BRACKETS
            if b_lo <= hi and b_hi >= lo
        )

    if plus_match:
        lo = int(plus_match.group(1))
        return sum(
            float(inf_age.get(label, 0.0) or 0.0)
            for label, _b_lo, b_hi in _AGE_BRACKETS
            if b_hi >= lo
        )

    return sum(
        float(inf_age.get(label, 0.0) or 0.0)
        for label, _b_lo, _b_hi in _AGE_BRACKETS
        if label.rstrip("+") in target_age
    )


def match_demographics_and_interests(
    product_profile: Dict[str, Any],
    influencer: Dict[str, Any]
) -> Tuple[float, List[str], List[str]]:
    """
    Evaluates audience demographic (age, gender) and target interest alignment.
    Prevents missing demographic/interest fields from inflating audience scores.
    Returns:
        (audience_score [0-100], strengths, limitations)
    """
    strengths = []
    limitations = []
    missing_dims = 0

    target_age = (product_profile.get("target_customer_age") or "").strip()
    target_gender = (product_profile.get("target_customer_gender") or "all").lower().strip()
    target_interests = [i.lower() for i in (product_profile.get("target_customer_interests") or [])]

    inf_age = influencer.get("audience_age")
    inf_gender = influencer.get("audience_gender_distribution")
    inf_interests = [i.lower() for i in (influencer.get("audience_interests") or [])]

    # 1. Age alignment
    if inf_age and target_age:
        age_sum = _compute_age_bracket_share(inf_age, target_age)
        age_score = min(100.0, max(15.0, age_sum * 140.0))
        if age_score >= 55.0:
            strengths.append(f"Audience age bracket corresponds to {target_age} target ({round(age_score, 1)}% match)")
        else:
            limitations.append(f"Limited audience share in {target_age} target age bracket")
    elif not inf_age:
        missing_dims += 1
        age_score = 45.0  # Conservative prior, never treated as strong match
        limitations.append("Audience age demographic data not disclosed by creator")
    else:
        age_score = 70.0

    # 2. Gender alignment
    norm_gender = (
        {str(k).lower(): float(v) for k, v in inf_gender.items() if v is not None}
        if isinstance(inf_gender, dict)
        else {}
    )
    if target_gender in ["all", "any", "unisex", ""]:
        if norm_gender:
            gender_score = 100.0
        else:
            missing_dims += 1
            gender_score = 55.0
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
            if share >= 0.52:
                strengths.append(f"Audience gender matches {target_gender} focus ({round(share * 100, 1)}%)")
            else:
                limitations.append(f"Audience gender skews away from {target_gender} target ({round(share * 100, 1)}%)")
        else:
            gender_score = 45.0
            limitations.append(f"Target gender '{target_gender}' not present in audience breakdown")
    else:
        missing_dims += 1
        gender_score = 45.0
        limitations.append("Audience gender breakdown unavailable")

    # 3. Target customer interests overlap
    if target_interests and inf_interests:
        matched = []
        for t_int in target_interests:
            t_tokens = set(re.findall(r"\w+", t_int))
            for i_int in inf_interests:
                i_tokens = set(re.findall(r"\w+", i_int))
                if t_tokens & i_tokens or t_int in i_int or i_int in t_int:
                    matched.append(t_int)
                    break
        overlap_pct = len(matched) / max(1, len(target_interests))
        interest_score = min(100.0, max(15.0, overlap_pct * 100.0))
        if matched:
            strengths.append(f"Audience interests align on: {', '.join(sorted(set(matched))[:3])}")
        else:
            limitations.append("Minimal tagged overlap in specific audience interests")
    elif not inf_interests:
        missing_dims += 1
        interest_score = 35.0
        limitations.append("No explicit audience interest tags found on profile")
    else:
        interest_score = 65.0

    # Weighted composite audience score with cap when audience fields are missing
    demographics = (age_score * 0.5) + (gender_score * 0.5)
    final_score = (demographics * 0.40) + (interest_score * 0.60)
    if missing_dims == 1:
        final_score = min(final_score, 80.0)
    elif missing_dims >= 2:
        final_score = min(final_score, 62.0)

    return round(final_score, 1), strengths, limitations


def match_budget_roi(
    product_profile: Dict[str, Any],
    influencer: Dict[str, Any],
    strict_budget: bool = False
) -> Tuple[float, float, str, List[str], List[str]]:
    """
    Evaluates budget compatibility and commercial ROI potential.
    Distinguishes verified rate cards from synthetic/benchmarked price estimates
    and honors both 'budget' and 'marketing_budget' keys.
    """
    strengths = []
    limitations = []
    raw_budget = product_profile.get("budget")
    if raw_budget is None:
        raw_budget = product_profile.get("marketing_budget")

    price = influencer.get("estimated_collaboration_price")
    is_estimated = bool(influencer.get("price_is_estimated")) or (price is None)
    followers = int(influencer.get("followers", 10_000) or 10_000)
    tier = influencer.get("follower_tier", "micro")
    er = float(influencer.get("engagement_rate", 3.0) or 3.0)

    if price is not None:
        cost = float(price)
        if is_estimated:
            basis = "Synthetic benchmark estimate (unverified)"
            limitations.append("Collaboration price is estimated (unverified rate card)")
        else:
            basis = "Verified rate card"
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
        limitations.append("Collaboration price is estimated from follower & engagement benchmarks")

    if raw_budget is None:
        limitations.append("Campaign budget not specified; neutral budget baseline applied")
        return 55.0, cost, basis, strengths, limitations

    budget = float(raw_budget)

    if cost <= budget:
        ratio = cost / budget
        if 0.25 <= ratio <= 0.85:
            budget_score = 92.0 + min(8.0, (0.85 - ratio) * 13.33)
        elif ratio < 0.25:
            budget_score = 84.0 + (ratio / 0.25) * 8.0
        else:
            budget_score = 86.0 + ((1.0 - ratio) / 0.15) * 6.0

        # Unverified/estimated prices should not outscore verified rate cards on budget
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
    influencer: Dict[str, Any]
) -> Tuple[float, List[str], List[str]]:
    """Evaluates geographical relevance."""
    strengths = []
    limitations = []
    target_loc = (product_profile.get("target_location") or "India").lower().strip()
    inf_loc = (influencer.get("audience_location") or "").lower().strip()

    if not inf_loc:
        return 45.0, [], ["Creator location not disclosed; neutral baseline applied"]

    if target_loc in ["india", "pan india", "nationwide", "all india"]:
        if "india" in inf_loc:
            strengths.append(f"Matches nationwide Indian audience ({influencer.get('audience_location')})")
            return 95.0, strengths, limitations
        return 70.0, [], ["Audience location primarily outside India"]

    target_tokens = set(re.findall(r"\w+", target_loc))
    inf_tokens = set(re.findall(r"\w+", inf_loc))

    if target_tokens & inf_tokens:
        strengths.append(f"Direct geographical proximity to target region ({influencer.get('audience_location')})")
        return 100.0, strengths, limitations

    if "india" in inf_loc:
        limitations.append(f"Creator based in {influencer.get('audience_location')}, differing from regional target {product_profile.get('target_location')}")
        return 65.0, strengths, limitations

    return 35.0, [], [f"Audience location ({influencer.get('audience_location')}) outside target region"]
