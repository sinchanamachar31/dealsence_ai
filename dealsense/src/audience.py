from typing import Dict, Any, Tuple, List, Optional
import re


def compute_audience_compatibility(
    product: Dict[str, Any],
    influencer: Dict[str, Any]
) -> Tuple[float, List[str], List[str]]:
    """
    Evaluates demographic (age, gender) and audience interest overlap.
    Returns:
        (audience_score [0-100], strengths, limitations)
    """
    strengths = []
    limitations = []

    target_age = product.get("target_customer_age", "")
    target_gender = (product.get("target_customer_gender") or "all").lower()
    target_interests = [i.lower() for i in product.get("target_customer_interests", [])]

    inf_age = influencer.get("audience_age")
    inf_gender = influencer.get("audience_gender_distribution")
    inf_interests = [i.lower() for i in influencer.get("audience_interests", [])]

    # 1. Age alignment (0 - 100)
    if inf_age and target_age:
        # Check matching brackets
        age_score = 0.0
        if "18-24" in target_age:
            age_score += inf_age.get("18-24", 0.0) * 100.0
        if "25-34" in target_age:
            age_score += inf_age.get("25-34", 0.0) * 100.0
        if "13-17" in target_age:
            age_score += inf_age.get("13-17", 0.0) * 100.0
        if "35-44" in target_age:
            age_score += inf_age.get("35-44", 0.0) * 100.0
        if "45" in target_age:
            age_score += inf_age.get("45+", 0.0) * 100.0
            
        age_score = min(100.0, max(20.0, age_score * 1.4))
        strengths.append(f"Strong age bracket alignment ({round(age_score, 1)}% match for {target_age})")
    elif not inf_age:
        age_score = 50.0  # Conservative prior, not 0 and not 100
        limitations.append("Audience age breakdown not disclosed by creator")
    else:
        age_score = 75.0

    # 2. Gender alignment (0 - 100)
    if target_gender in ["all", "any", "unisex", ""]:
        gender_score = 100.0
    elif inf_gender:
        if target_gender in inf_gender:
            share = inf_gender.get(target_gender, 0.5)
            gender_score = min(100.0, share * 135.0)
            if share >= 0.55:
                strengths.append(f"Target gender skew matches customer profile ({round(share * 100, 1)}% {target_gender})")
            else:
                limitations.append(f"Audience gender leans {1.0 - share:.1%} opposite to target {target_gender}")
        else:
            gender_score = 50.0
    else:
        gender_score = 50.0
        limitations.append("Audience gender distribution not available")

    # 3. Interests overlap (0 - 100)
    if target_interests and inf_interests:
        matched = []
        for t_int in target_interests:
            t_words = set(re.findall(r"\w+", t_int))
            for i_int in inf_interests:
                i_words = set(re.findall(r"\w+", i_int))
                if t_words & i_words or t_int in i_int or i_int in t_int:
                    matched.append(t_int)
                    break
        overlap_ratio = len(matched) / max(1, len(target_interests))
        interest_score = min(100.0, max(15.0, overlap_ratio * 100.0))
        if matched:
            strengths.append(f"Audience interests align on: {', '.join(set(matched[:3]))}")
        else:
            limitations.append("Low direct overlap in tagged audience interests")
    elif not inf_interests:
        interest_score = 40.0
        limitations.append("Creator has no tagged audience interest labels")
    else:
        interest_score = 60.0

    # Composite audience score: 40% demographics (age+gender) + 60% interests
    demographics_score = (age_score * 0.5) + (gender_score * 0.5)
    final_score = (demographics_score * 0.4) + (interest_score * 0.6)

    return round(final_score, 2), strengths, limitations


def compute_budget_compatibility(
    product: Dict[str, Any],
    influencer: Dict[str, Any]
) -> Tuple[float, Optional[float], str, List[str], List[str]]:
    """
    Evaluates marketing budget vs creator collaboration cost.
    Returns:
        (budget_score [0-100], estimated_price, estimation_basis, strengths, limitations)
    """
    strengths = []
    limitations = []
    budget = product.get("marketing_budget")
    price = influencer.get("estimated_collaboration_price")
    followers = influencer.get("followers", 10_000)
    tier = influencer.get("follower_tier", "micro")
    er = influencer.get("engagement_rate", 2.5)

    if price is not None:
        estimated_price = float(price)
        basis = "Historical rate card"
    else:
        # Standard industry benchmark rate
        er_factor = max(0.8, er / 3.0)
        if tier == "nano":
            estimated_price = round(followers * 0.50 * er_factor / 100) * 100
        elif tier == "micro":
            estimated_price = round(followers * 0.35 * er_factor / 500) * 500
        elif tier == "macro":
            estimated_price = round(followers * 0.22 * er_factor / 1000) * 1000
        else:
            estimated_price = round(followers * 0.15 * er_factor / 5000) * 5000
        basis = f"Estimated via Indian industry benchmark for {tier} creator"
        limitations.append("Collaboration price is estimated from follower & engagement benchmarks")

    if budget is None or budget <= 0:
        return 80.0, estimated_price, basis, ["No specific budget constraint specified"], []

    budget = float(budget)
    if estimated_price <= budget:
        ratio = estimated_price / budget
        # Within budget!
        # If price is 50-95% of budget, it's the ideal sweet spot for maximum ROI
        if ratio >= 0.3:
            budget_score = 90.0 + min(10.0, (1.0 - ratio) * 15.0)
        else:
            # Very cheap compared to budget (e.g. nano creator for a huge budget)
            budget_score = 80.0
        strengths.append(f"Comfortably within marketing budget (Est. ₹{estimated_price:,.0f} vs ₹{budget:,.0f} budget)")
    else:
        # Exceeds budget
        overrun = (estimated_price - budget) / budget
        budget_score = max(10.0, 80.0 - (overrun * 70.0))
        limitations.append(f"Estimated collaboration cost (₹{estimated_price:,.0f}) exceeds budget (₹{budget:,.0f}) by {round(overrun * 100, 1)}%")

    return round(budget_score, 2), estimated_price, basis, strengths, limitations


def compute_location_compatibility(
    product: Dict[str, Any],
    influencer: Dict[str, Any]
) -> Tuple[float, List[str], List[str]]:
    """
    Evaluates geographic suitability.
    Returns:
        (location_score [0-100], strengths, limitations)
    """
    strengths = []
    limitations = []
    target_loc = (product.get("target_location") or "India").lower().strip()
    inf_loc = (influencer.get("audience_location") or "").lower().strip()

    if not inf_loc:
        return 45.0, [], ["Creator location not specified; neutral baseline applied"]

    if target_loc in ["india", "pan india", "nationwide", "all india"]:
        if "india" in inf_loc:
            strengths.append(f"Creator base matches nationwide Indian audience ({influencer.get('audience_location')})")
            return 95.0, strengths, limitations
        return 70.0, [], ["Audience location outside primary Indian target"]

    # Target is city/region specific
    target_words = set(re.findall(r"\w+", target_loc))
    inf_words = set(re.findall(r"\w+", inf_loc))

    if target_words & inf_words:
        strengths.append(f"Direct geographical proximity to target market ({influencer.get('audience_location')})")
        return 100.0, strengths, limitations

    if "india" in inf_loc:
        limitations.append(f"Creator based in {influencer.get('audience_location')}, which differs from specific target {product.get('target_location')}")
        return 65.0, strengths, limitations

    return 35.0, [], [f"Audience location ({influencer.get('audience_location')}) does not match target region"]
