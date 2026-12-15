"""Constrained Multi-Influencer Campaign Optimizer for DealSense AI (Phase 13).

Selects an optimal, deduplicated combination of influencers under a hard total
campaign budget using greedy cardinality-feasible marginal-gain optimization plus
a 2-opt local swap refinement pass. Reuses `SmartMatchingEngine` (hybrid sentence
embeddings + TF-IDF, audience, engagement, budget, location, Trust Radar, Fraud &
Anomaly Detector) and `CampaignPerformancePredictor` heuristic benchmarks without
training supervised ROI models or claiming real-world conversions.
"""

import math

from ai_engine.recommendation.audience_matcher import evaluate_budget_fit
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from ai_engine.prediction.campaign_predictor import CampaignPerformancePredictor
from ai_engine.recommendation.matching_engine import (
    SmartMatchingEngine,
    _VALID_CANDIDATE_SOURCES,
)

VALID_OBJECTIVES = (
    "maximum_reach",
    "maximum_engagement",
    "best_audience_match",
    "balanced_campaign",
)

_OBJECTIVE_ALIASES = {
    "maximum_reach": "maximum_reach",
    "maximum reach": "maximum_reach",
    "max reach": "maximum_reach",
    "reach": "maximum_reach",
    "audience reach": "maximum_reach",
    "brand awareness": "maximum_reach",
    "maximum_engagement": "maximum_engagement",
    "maximum engagement": "maximum_engagement",
    "max engagement": "maximum_engagement",
    "engagement": "maximum_engagement",
    "community engagement": "maximum_engagement",
    "sales & conversions": "maximum_engagement",
    "direct conversions": "maximum_engagement",
    "best_audience_match": "best_audience_match",
    "best audience match": "best_audience_match",
    "audience match": "best_audience_match",
    "audience": "best_audience_match",
    "targeting": "best_audience_match",
    "balanced_campaign": "balanced_campaign",
    "balanced campaign": "balanced_campaign",
    "balanced": "balanced_campaign",
    "default": "balanced_campaign",
    "product launch": "balanced_campaign",
    "website traffic": "balanced_campaign",
}

_VALID_CREATOR_TIERS = frozenset({"nano", "micro", "macro", "mega"})

_OBJECTIVE_ENGINE_WEIGHTS = {
    "maximum_reach": {
        "niche_weight": 0.30,
        "audience_weight": 0.22,
        "engagement_weight": 0.18,
        "budget_weight": 0.18,
        "location_weight": 0.12,
    },
    "maximum_engagement": {
        "niche_weight": 0.30,
        "audience_weight": 0.22,
        "engagement_weight": 0.26,
        "budget_weight": 0.13,
        "location_weight": 0.09,
    },
    "best_audience_match": {
        "niche_weight": 0.30,
        "audience_weight": 0.35,
        "engagement_weight": 0.14,
        "budget_weight": 0.10,
        "location_weight": 0.11,
    },
    "balanced_campaign": {
        "niche_weight": 0.38,
        "audience_weight": 0.27,
        "engagement_weight": 0.17,
        "budget_weight": 0.11,
        "location_weight": 0.07,
    },
}

_RELEVANT_NICHE_FLOOR = 40.0


def normalize_campaign_objective(objective: Optional[str]) -> str:
    """Validates and maps campaign objective strings to canonical optimizer modes."""
    if objective is None or not str(objective).strip():
        return "balanced_campaign"
    cleaned = str(objective).strip().lower().replace("-", " ")
    cleaned_norm = " ".join(cleaned.split())
    mapped = _OBJECTIVE_ALIASES.get(cleaned_norm) or _OBJECTIVE_ALIASES.get(
        cleaned_norm.replace(" ", "_")
    )
    if not mapped:
        raise ValueError(
            "campaign_objective must be one of: maximum_reach, maximum_engagement, "
            "best_audience_match, balanced_campaign."
        )
    return mapped


def normalize_preferred_tiers(preferred_tiers: Optional[Sequence[str]]) -> Optional[Set[str]]:
    """Normalizes optional creator tier filter list cleanly."""
    if preferred_tiers is None:
        return None
    if isinstance(preferred_tiers, str):
        preferred_tiers = [preferred_tiers]
    normed: Set[str] = set()
    for raw in preferred_tiers:
        t = str(raw or "").strip().lower()
        if not t or t in {"any", "all"}:
            return None
        if t not in _VALID_CREATOR_TIERS:
            raise ValueError(
                f"Invalid follower tier '{raw}'. Allowed tiers: nano, micro, macro, mega."
            )
        normed.add(t)
    return normed if normed else None


class CampaignOptimizer:
    """Optimizes multi-influencer campaign bundles and budget allocation."""

    def __init__(
        self,
        matching_engine: Optional[SmartMatchingEngine] = None,
        performance_predictor: Optional[CampaignPerformancePredictor] = None,
    ):
        self.matching_engine = matching_engine or SmartMatchingEngine()
        self.predictor = performance_predictor or CampaignPerformancePredictor()

    def _prefilter_eligible_ids(
        self,
        total_budget: float,
        budget_currency: str,
        allowed_tiers: Optional[Set[str]],
        min_confidence: Optional[float],
        exclude_high_risk: bool,
        candidate_pool_ids: Optional[Set[str]],
        candidate_source: str = "synthetic_dataset",
        external_candidates: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> Tuple[Set[str], Dict[str, Dict[str, Any]], Dict[str, float]]:
        """Collects affordable, deduplicated, tier/trust-eligible creator IDs without mutating dataset."""
        source_norm = str(candidate_source or "synthetic_dataset").strip().lower()
        if source_norm not in _VALID_CANDIDATE_SOURCES:
            raise ValueError(
                "'candidate_source' must be one of: synthetic_dataset, instagram_backend, combined."
            )

        self.matching_engine._ensure_cache()
        if source_norm == "synthetic_dataset":
            pool_entries = list(self.matching_engine._cached_records)
        else:
            start_offset = (
                len(self.matching_engine.influencers)
                if source_norm == "combined"
                else 0
            )
            _, ext_entries = self.matching_engine._prepare_external_entries(
                external_candidates=external_candidates,
                start_offset=start_offset,
            )
            if source_norm == "instagram_backend":
                pool_entries = ext_entries
            else:
                ext_handles = {entry[2].lower() for entry in ext_entries if entry[2]}
                ext_ids = {
                    str(entry[1].get("influencer_id") or "").strip().lower()
                    for entry in ext_entries
                    if entry[1].get("influencer_id")
                }
                base_filtered = [
                    entry
                    for entry in self.matching_engine._cached_records
                    if entry[2].lower() not in ext_handles
                    and (
                        not str(entry[1].get("influencer_id") or "").strip()
                        or str(entry[1].get("influencer_id") or "").strip().lower() not in ext_ids
                    )
                ]
                pool_entries = base_filtered + ext_entries

        eligible_ids: Set[str] = set()
        raw_by_id: Dict[str, Dict[str, Any]] = {}
        cost_by_id: Dict[str, float] = {}

        for entry in pool_entries:
            inf = entry[1]
            inf_id = str(inf.get("influencer_id") or "")
            if not inf_id:
                continue
            ext_cid = inf.get("external_creator_id")
            if candidate_pool_ids is not None and (
                inf_id not in candidate_pool_ids
                and (ext_cid is None or str(ext_cid) not in candidate_pool_ids)
            ):
                continue

            tier = str(entry[3] or "").strip().lower()
            conf_score = float(entry[4])
            trust_radar = entry[16]

            if allowed_tiers is not None and tier not in allowed_tiers:
                continue
            if min_confidence is not None and conf_score < min_confidence:
                continue

            if exclude_high_risk:
                risk_lvl = str(trust_radar.get("risk_level") or "")
                anom_status = str(trust_radar.get("anomaly_status") or "")
                if risk_lvl.startswith("High Caution") or anom_status == "High Review Priority":
                    continue

            price = evaluate_budget_fit({"budget": total_budget, "budget_currency": budget_currency}, inf)
            if not price["strict_eligible"]:
                continue
            cost = price["fee"]

            eligible_ids.add(inf_id)
            raw_by_id[inf_id] = inf
            cost_by_id[inf_id] = cost

        return eligible_ids, raw_by_id, cost_by_id

    def _score_candidates(
        self,
        recs: List[Dict[str, Any]],
        raw_by_id: Dict[str, Dict[str, Any]],
        objective: str,
    ) -> List[Dict[str, Any]]:
        """Computes normalized per-candidate objective utility and heuristic reach/interaction stats."""
        if not recs:
            return []

        enriched: List[Dict[str, Any]] = []
        seen_ids: Set[str] = set()
        seen_handles: Set[str] = set()
        raw_reaches: List[float] = []
        raw_interactions: List[float] = []

        for rec in recs:
            cid = str(rec.get("influencer_id") or "")
            handle = str(rec.get("instagram_handle") or "").lower()
            if not cid or cid in seen_ids or (handle and handle in seen_handles):
                continue

            cost = rec.get("estimated_collaboration_cost")
            if cost is None or not math.isfinite(cost) or cost < 0.0:
                continue

            raw_inf = raw_by_id.get(cid, {})
            perf = self.predictor.predict_campaign_performance(raw_inf or rec)
            est = perf["estimated_metrics"]
            reach = est["organic_reach_range"]
            interactions = est["total_interactions_range"]
            if reach["min"] is None or interactions["min"] is None:
                continue
            avg_reach = (reach["min"] + reach["max"]) / 2.0
            avg_inter = (interactions["min"] + interactions["max"]) / 2.0

            seen_ids.add(cid)
            if handle:
                seen_handles.add(handle)
            raw_reaches.append(math.log1p(max(0.0, avg_reach)))
            raw_interactions.append(math.log1p(max(0.0, avg_inter)))

            enriched.append(
                {
                    "rec": rec,
                    "cost": round(cost, 2),
                    "reach_range": est["organic_reach_range"],
                    "interactions_range": est["total_interactions_range"],
                    "log_reach": math.log1p(max(0.0, avg_reach)),
                    "log_inter": math.log1p(max(0.0, avg_inter)),
                }
            )

        if not enriched:
            return []

        max_log_reach = max(raw_reaches) if max(raw_reaches) > 0 else 1.0
        min_log_reach = min(raw_reaches)
        span_reach = max(1e-6, max_log_reach - min_log_reach)

        max_log_inter = max(raw_interactions) if max(raw_interactions) > 0 else 1.0
        min_log_inter = min(raw_interactions)
        span_inter = max(1e-6, max_log_inter - min_log_inter)

        for item in enriched:
            rec = item["rec"]
            reach_norm = (
                ((item["log_reach"] - min_log_reach) / span_reach) * 100.0
                if len(enriched) > 1
                else 75.0
            )
            inter_norm = (
                ((item["log_inter"] - min_log_inter) / span_inter) * 100.0
                if len(enriched) > 1
                else 75.0
            )

            radar = rec.get("trust_radar") or {}
            risk_lvl = str(radar.get("risk_level") or "")
            anom_score = float(radar.get("anomaly_risk_score") or 0.0)
            anom_status = str(radar.get("anomaly_status") or "Normal Pattern")

            risk_penalty = min(14.0, anom_score * 0.12)
            if risk_lvl.startswith("High Caution"):
                risk_penalty = max(risk_penalty, 10.0)
            elif anom_status == "High Review Priority":
                risk_penalty = max(risk_penalty, 8.0)
            elif risk_lvl.startswith("Moderate Attention"):
                risk_penalty = max(risk_penalty, 3.0)

            base_util = self._objective_score(rec, reach_norm, inter_norm, objective)
            niche_sc = float(rec.get("niche_score") or 0.0)
            # Strong utility penalty when a candidate is outside the target product category.
            relevance_penalty = 18.0 if niche_sc < 25.0 else (8.0 if niche_sc < _RELEVANT_NICHE_FLOOR else 0.0)
            item["reach_norm"] = round(reach_norm, 2)
            item["inter_norm"] = round(inter_norm, 2)
            item["relevance_penalty"] = relevance_penalty
            item["risk_penalty"] = round(risk_penalty, 2)
            item["base_utility"] = round(max(1.0, base_util - risk_penalty - relevance_penalty), 3)

        return enriched

    @staticmethod
    def _objective_score(
        rec: Dict[str, Any],
        reach_norm: float,
        inter_norm: float,
        objective: str,
    ) -> float:
        rel_score = float(rec.get("match_score") or 0.0)
        eng_score = float(rec.get("engagement_score") or 0.0)
        aud_match = 0.70 * float(rec.get("audience_score") or 0.0) + 0.30 * float(
            rec.get("location_score") or 0.0
        )
        sem_sim = rec.get("semantic_similarity")
        sem_pct = (
            float(sem_sim) * 100.0
            if sem_sim is not None
            else float(rec.get("tfidf_similarity") or 0.0) * 100.0
        )
        if objective == "maximum_reach":
            return 0.45 * reach_norm + 0.30 * rel_score + 0.15 * sem_pct + 0.10 * eng_score
        if objective == "maximum_engagement":
            return 0.40 * eng_score + 0.25 * inter_norm + 0.25 * rel_score + 0.10 * aud_match
        if objective == "best_audience_match":
            return 0.45 * aud_match + 0.30 * rel_score + 0.15 * sem_pct + 0.10 * eng_score
        return 0.50 * rel_score + 0.20 * eng_score + 0.15 * reach_norm + 0.15 * aud_match

    def _rescore_objective(
        self,
        candidates: List[Dict[str, Any]],
        objective: str,
    ) -> List[Dict[str, Any]]:
        """Re-weights already-enriched candidate metrics for an alternate campaign objective."""
        res = []
        for item in candidates:
            base_util = self._objective_score(
                item["rec"], item["reach_norm"], item["inter_norm"], objective
            )
            copied = dict(item)
            copied["base_utility"] = round(
                max(1.0, base_util - item["risk_penalty"] - item.get("relevance_penalty", 0.0)), 3
            )
            res.append(copied)
        return res

    @staticmethod
    def _max_feasible_count(costs: Sequence[float], total_budget: float, cap: int) -> int:
        spent = 0.0
        cnt = 0
        for c in sorted(costs):
            if spent + c <= total_budget + 1e-9:
                spent = round(spent + c, 2)
                cnt += 1
                if cnt >= cap:
                    break
            else:
                break
        return cnt

    @staticmethod
    def _reserve_min_cost(
        remaining_items: Sequence[Dict[str, Any]],
        exclude_id: str,
        needed_more: int,
    ) -> float:
        if needed_more <= 0:
            return 0.0
        cheapest = sorted(
            item["cost"]
            for item in remaining_items
            if item["rec"]["influencer_id"] != exclude_id
        )
        if len(cheapest) < needed_more:
            return float("inf")
        return sum(cheapest[:needed_more])

    @staticmethod
    def _bundle_objective(
        bundle: Sequence[Dict[str, Any]],
        tier_diversity: bool,
        diversity_weight: float,
    ) -> float:
        if not bundle:
            return 0.0
        tier_counts: Dict[str, int] = {}
        score = 0.0
        for item in bundle:
            tier = str(item["rec"].get("follower_tier") or "unknown").lower()
            prev = tier_counts.get(tier, 0)
            if tier_diversity:
                div_factor = 1.0 if prev == 0 else (0.90 ** prev)
                div_bonus = (18.0 * diversity_weight) if prev == 0 else 0.0
            else:
                div_factor = 1.0
                div_bonus = 0.0
            score += item["base_utility"] * div_factor + div_bonus
            tier_counts[tier] = prev + 1
        return round(score, 4)

    def _select_bundle(
        self,
        candidates: List[Dict[str, Any]],
        total_budget: float,
        target_count: int,
        min_count: int,
        max_count: int,
        tier_diversity: bool,
        diversity_weight: float,
        excluded_ids: Optional[Set[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Greedy cardinality-feasible marginal-gain selection + 2-opt swap refinement."""
        pool = [
            c
            for c in candidates
            if (excluded_ids is None or c["rec"]["influencer_id"] not in excluded_ids)
            and c["cost"] <= total_budget + 1e-9
        ]
        if not pool:
            return []

        costs = [c["cost"] for c in pool]
        max_pack = self._max_feasible_count(costs, total_budget, max_count)
        if max_pack == 0:
            return []

        desired_target = min(max_pack, max(min_count, target_count))
        selected: List[Dict[str, Any]] = []
        remaining = list(pool)
        spent = 0.0
        tier_counts: Dict[str, int] = {}

        # Phase A: Cardinality-feasible greedy construction up to desired_target
        while remaining and len(selected) < max_pack:
            need_after = max(0, desired_target - len(selected) - 1)
            best_item = None
            best_gain = -float("inf")

            for cand in remaining:
                new_spent = round(spent + cand["cost"], 2)
                if new_spent > total_budget + 1e-9:
                    continue
                if need_after > 0:
                    reserve = self._reserve_min_cost(
                        remaining, cand["rec"]["influencer_id"], need_after
                    )
                    if new_spent + reserve > total_budget + 1e-9:
                        continue

                tier = str(cand["rec"].get("follower_tier") or "unknown").lower()
                prev = tier_counts.get(tier, 0)
                if tier_diversity:
                    div_factor = 1.0 if prev == 0 else (0.90 ** prev)
                    div_bonus = (18.0 * diversity_weight) if prev == 0 else 0.0
                else:
                    div_factor = 1.0
                    div_bonus = 0.0

                gain = cand["base_utility"] * div_factor + div_bonus
                # Gentle cost efficiency nudge while trying to pack multiple creators
                if desired_target > 1:
                    cost_ratio = cand["cost"] / max(1.0, total_budget)
                    gain += (1.0 - min(1.0, cost_ratio)) * 3.0

                if gain > best_gain + 1e-9 or (
                    abs(gain - best_gain) <= 1e-9
                    and best_item is not None
                    and cand["rec"]["influencer_id"] < best_item["rec"]["influencer_id"]
                ):
                    best_gain = gain
                    best_item = cand

            if best_item is None:
                break

            selected.append(best_item)
            spent = round(spent + best_item["cost"], 2)
            t = str(best_item["rec"].get("follower_tier") or "unknown").lower()
            tier_counts[t] = tier_counts.get(t, 0) + 1
            chosen_id = best_item["rec"]["influencer_id"]
            remaining = [r for r in remaining if r["rec"]["influencer_id"] != chosen_id]

            # Stop once we reach desired target (unless caller wants up to target already reached)
            if len(selected) >= desired_target:
                break

        # Phase B: 1-for-1 swap local improvement preserving count & budget ceiling
        selected_ids = {s["rec"]["influencer_id"] for s in selected}
        unselected_top = [
            c for c in pool if c["rec"]["influencer_id"] not in selected_ids
        ][:60]
        cur_score = self._bundle_objective(selected, tier_diversity, diversity_weight)
        cur_spent = round(sum(s["cost"] for s in selected), 2)

        improved = True
        passes = 0
        while improved and passes < 3:
            improved = False
            passes += 1
            for s_idx, out_item in enumerate(selected):
                for in_item in unselected_top:
                    if in_item["rec"]["influencer_id"] in selected_ids:
                        continue
                    trial_spent = round(cur_spent - out_item["cost"] + in_item["cost"], 2)
                    if trial_spent > total_budget + 1e-9:
                        continue
                    trial_bundle = list(selected)
                    trial_bundle[s_idx] = in_item
                    trial_score = self._bundle_objective(
                        trial_bundle, tier_diversity, diversity_weight
                    )
                    if trial_score > cur_score + 1e-6:
                        selected_ids.remove(out_item["rec"]["influencer_id"])
                        selected_ids.add(in_item["rec"]["influencer_id"])
                        selected = trial_bundle
                        cur_score = trial_score
                        cur_spent = trial_spent
                        improved = True
                        break
                if improved:
                    break

        selected.sort(key=lambda x: (-x["rec"]["match_score"], x["rec"]["influencer_id"]))
        return selected

    @staticmethod
    def _format_plan(
        bundle: Sequence[Dict[str, Any]],
        total_budget: float,
        objective: str,
        tier_diversity: bool,
        diversity_weight: float,
        plan_label: str = "Primary Optimized Plan",
    ) -> Dict[str, Any]:
        allocations: List[Dict[str, Any]] = []
        tier_dist: Dict[str, int] = {}
        trust_warnings: List[str] = []
        seen_warnings: Set[str] = set()
        est_reach_min = 0
        est_reach_max = 0
        est_inter_min = 0
        est_inter_max = 0
        total_allocated = 0.0

        for item in bundle:
            rec = item["rec"]
            cost = round(float(item["cost"]), 2)
            total_allocated = round(total_allocated + cost, 2)
            tier = str(rec.get("follower_tier") or "unknown").lower()
            tier_dist[tier] = tier_dist.get(tier, 0) + 1

            est_reach_min += int(item["reach_range"]["min"])
            est_reach_max += int(item["reach_range"]["max"])
            est_inter_min += int(item["interactions_range"]["min"])
            est_inter_max += int(item["interactions_range"]["max"])

            radar = rec.get("trust_radar") or {}
            risk_level = str(radar.get("risk_level") or "Unknown")
            anom_status = str(radar.get("anomaly_status") or "Normal Pattern")
            anom_risk = float(radar.get("anomaly_risk_score") or 0.0)
            price_is_est = bool(rec.get("price_is_estimated"))

            if risk_level.startswith("High Caution") or anom_status == "High Review Priority":
                w = (
                    f"{rec['instagram_handle']}: {risk_level} "
                    f"(anomaly status: {anom_status}, score: {anom_risk}/100)"
                )
                if w not in seen_warnings:
                    seen_warnings.add(w)
                    trust_warnings.append(w)
            elif risk_level.startswith("Moderate Attention"):
                w = f"{rec['instagram_handle']}: {risk_level}"
                if w not in seen_warnings:
                    seen_warnings.add(w)
                    trust_warnings.append(w)

            if price_is_est:
                pw = (
                    f"{rec['instagram_handle']}: Collaboration price (₹{cost:,.0f}) is an "
                    "unverified synthetic benchmark estimate."
                )
                if pw not in seen_warnings:
                    seen_warnings.add(pw)
                    trust_warnings.append(pw)

            share_pct = round((cost / total_budget) * 100.0, 2) if total_budget > 0 else 0.0
            role_bits = [
                f"Selected for {objective.replace('_', ' ')} utility ({item['base_utility']:.1f})",
                f"tier diversity slot ({tier})",
                f"match score {rec['match_score']}/100",
            ]
            if rec.get("semantic_similarity") is not None:
                role_bits.append(f"semantic sim {rec['semantic_similarity']:.3f}")
            if price_is_est:
                role_bits.append("estimated rate card")

            allocations.append(
                {
                    "influencer_id": rec["influencer_id"],
                    "external_creator_id": rec.get("external_creator_id"),
                    "candidate_source": rec.get("candidate_source", "synthetic_dataset"),
                    "instagram_handle": rec["instagram_handle"],
                    "name": rec.get("name"),
                    "profile_link": rec.get("profile_link"),
                    "content_niche": rec.get("content_niche"),
                    "follower_tier": tier,
                    "followers": rec.get("followers"),
                    "engagement_rate": rec.get("engagement_rate"),
                    "estimated_collaboration_price": cost,
                    "price_is_estimated": price_is_est,
                    "cost_estimation_basis": rec.get("cost_estimation_basis"),
                    "allocated_budget": cost,
                    "budget_share_pct": share_pct,
                    "recommendation_score": rec["match_score"],
                    "semantic_similarity": rec.get("semantic_similarity"),
                    "tfidf_similarity": rec.get("tfidf_similarity"),
                    "matching_mode": rec.get("matching_mode"),
                    "trust_risk": {
                        "risk_level": risk_level,
                        "anomaly_status": anom_status,
                        "anomaly_risk_score": anom_risk,
                        "evidence_confidence_score": radar.get("evidence_confidence_score"),
                        "anomaly_flags": radar.get("anomaly_flags", []),
                    },
                    "tier_compatibility": rec.get("tier_compatibility"),
                    "selection_reason": "; ".join(role_bits) + ".",
                    "match_reason": rec.get("reason"),
                }
            )

        remaining_budget = round(max(0.0, total_budget - total_allocated), 2)
        utilization_pct = (
            round((total_allocated / total_budget) * 100.0, 2) if total_budget > 0 else 0.0
        )
        obj_score = CampaignOptimizer._bundle_objective(bundle, tier_diversity, diversity_weight)

        return {
            "plan_name": plan_label,
            "campaign_objective": objective,
            "selected_count": len(allocations),
            "total_budget": round(total_budget, 2),
            "total_allocated_budget": total_allocated,
            "remaining_budget": remaining_budget,
            "budget_utilization_pct": utilization_pct,
            "objective_score": obj_score,
            "tier_distribution": tier_dist,
            "estimated_campaign_metrics": {
                "prediction_type": "EXPERIMENTAL_HEURISTIC_ESTIMATE",
                "estimated_organic_reach_range": {"min": est_reach_min, "max": est_reach_max},
                "estimated_interactions_range": {"min": est_inter_min, "max": est_inter_max},
                "actual_roi_and_conversions": "CANNOT_ACCURATELY_PREDICT",
                "disclaimer": (
                    "Combined reach and interaction ranges are tier-benchmark heuristics only; "
                    "actual campaign conversions and financial ROI depend on external creative, pricing, and checkout factors."
                ),
            },
            "trust_warnings": trust_warnings,
            "influencer_allocations": allocations,
        }

    def optimize_campaign(
        self,
        product_profile: Dict[str, Any],
        marketing_budget: Optional[float] = None,
        campaign_objective: Optional[str] = "balanced_campaign",
        preferred_influencer_count: int = 5,
        min_influencers: Optional[int] = None,
        max_influencers: Optional[int] = None,
        preferred_tiers: Optional[Sequence[str]] = None,
        tier_diversity: bool = True,
        diversity_weight: float = 0.20,
        exclude_high_risk: bool = False,
        min_confidence: Optional[float] = None,
        matching_mode: Optional[str] = None,
        semantic_weights: Optional[Dict[str, float]] = None,
        include_alternatives: bool = True,
        candidate_pool_ids: Optional[Sequence[str]] = None,
        external_candidates: Optional[Sequence[Dict[str, Any]]] = None,
        candidate_source: str = "synthetic_dataset",
    ) -> Dict[str, Any]:
        """Selects an optimal, budget-constrained multi-influencer campaign and alternatives."""
        raw_budget = (
            marketing_budget
            if marketing_budget is not None
            else (
                product_profile.get("marketing_budget")
                if product_profile.get("marketing_budget") is not None
                else product_profile.get("budget")
            )
        )
        if raw_budget is None or isinstance(raw_budget, bool):
            raise ValueError("'marketing_budget' must be a finite non-negative number.")
        try:
            total_budget = float(raw_budget)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("'marketing_budget' must be a finite non-negative number.") from exc
        if not math.isfinite(total_budget) or total_budget < 0.0:
            raise ValueError("'marketing_budget' must be a finite non-negative number.")

        if isinstance(preferred_influencer_count, bool) or int(preferred_influencer_count) < 1:
            raise ValueError("'preferred_influencer_count' must be >= 1.")
        target_count = int(preferred_influencer_count)

        eff_min = int(min_influencers) if min_influencers is not None else min(target_count, 2)
        eff_max = int(max_influencers) if max_influencers is not None else target_count
        if eff_min < 1:
            raise ValueError("'min_influencers' must be >= 1.")
        if eff_max < eff_min:
            raise ValueError("'max_influencers' must be >= 'min_influencers'.")
        target_count = min(eff_max, max(eff_min, target_count))

        if isinstance(diversity_weight, bool) or not math.isfinite(float(diversity_weight)) or not (0.0 <= float(diversity_weight) <= 1.0):
            raise ValueError("'diversity_weight' must be between 0.0 and 1.0.")
        div_w = float(diversity_weight)

        norm_objective = normalize_campaign_objective(campaign_objective)
        allowed_tiers = normalize_preferred_tiers(preferred_tiers)
        pool_filter = set(candidate_pool_ids) if candidate_pool_ids is not None else None
        source_norm = str(candidate_source or "synthetic_dataset").strip().lower()

        enriched_prod = dict(product_profile)
        enriched_prod["marketing_budget"] = total_budget
        enriched_prod["budget"] = total_budget
        enriched_prod["tier_guidance_enabled"] = False  # Optimizer manages multi-tier mix directly

        eligible_ids, raw_by_id, cost_by_id = self._prefilter_eligible_ids(
            total_budget=total_budget,
            budget_currency=enriched_prod.get("budget_currency", "INR"),
            allowed_tiers=allowed_tiers,
            min_confidence=min_confidence,
            exclude_high_risk=exclude_high_risk,
            candidate_pool_ids=pool_filter,
            candidate_source=source_norm,
            external_candidates=external_candidates,
        )

        warnings: List[str] = []
        if not eligible_ids:
            return {
                "status": "no_feasible_combination",
                "candidate_source": source_norm,
                "product": enriched_prod.get("product_name"),
                "category": enriched_prod.get("product_category"),
                "campaign_objective": norm_objective,
                "requested_influencer_count": target_count,
                "min_influencers": eff_min,
                "max_influencers": eff_max,
                "selected_count": 0,
                "total_budget": round(total_budget, 2),
                "total_allocated_budget": 0.0,
                "remaining_budget": round(total_budget, 2),
                "budget_utilization_pct": 0.0,
                "tier_distribution": {},
                "trust_warnings": [],
                "warnings": [
                    "No eligible creators have comparable confirmed quotes within the budget, tier, and trust constraints."
                ],
                "plan_explanation": (
                    f"No valid campaign combination could be formed under ₹{total_budget:,.2f} budget "
                    "with the current tier/confidence filters."
                ),
                "influencer_allocations": [],
                "estimated_campaign_metrics": {
                    "prediction_type": "EXPERIMENTAL_HEURISTIC_ESTIMATE",
                    "estimated_organic_reach_range": {"min": 0, "max": 0},
                    "estimated_interactions_range": {"min": 0, "max": 0},
                    "actual_roi_and_conversions": "CANNOT_ACCURATELY_PREDICT",
                },
                "alternative_combinations": [],
            }

        # Evaluate relevant feasible candidates once using SmartMatchingEngine
        eval_pool_limit = min(len(eligible_ids), 80)
        recs = self.matching_engine.recommend(
            product_profile=enriched_prod,
            weights=_OBJECTIVE_ENGINE_WEIGHTS[norm_objective],
            top_k=eval_pool_limit,
            strict_budget=True,
            preferred_tier="any",
            min_confidence=min_confidence,
            candidate_ids=eligible_ids,
            matching_mode=matching_mode,
            semantic_weights=semantic_weights,
            external_candidates=external_candidates,
            candidate_source=source_norm,
        )

        # Fetch affordable tail candidates ONLY if top slice cannot satisfy target_count under total_budget
        affordable_pack = self._max_feasible_count(
            [r["estimated_collaboration_cost"] for r in recs if r.get("estimated_collaboration_cost") is not None],
            total_budget,
            target_count,
        )
        if affordable_pack < target_count and len(eligible_ids) > eval_pool_limit:
            selected_seen = {r["influencer_id"] for r in recs}
            cheapest_extra = sorted(
                (inf_id for inf_id in eligible_ids if inf_id not in selected_seen),
                key=lambda cid: cost_by_id.get(cid, float("inf")),
            )[:40]
            if cheapest_extra:
                extra_recs = self.matching_engine.recommend(
                    product_profile=enriched_prod,
                    weights=_OBJECTIVE_ENGINE_WEIGHTS[norm_objective],
                    top_k=len(cheapest_extra),
                    strict_budget=True,
                    preferred_tier="any",
                    min_confidence=min_confidence,
                    candidate_ids=cheapest_extra,
                    matching_mode=matching_mode,
                    semantic_weights=semantic_weights,
                    external_candidates=external_candidates,
                    candidate_source=source_norm,
                )
                recs.extend(extra_recs)

        candidates = self._score_candidates(recs, raw_by_id, norm_objective)
        relevant_candidates = [
            c for c in candidates if float(c["rec"].get("niche_score") or 0.0) >= _RELEVANT_NICHE_FLOOR
        ]
        feasible_rel_count = self._max_feasible_count(
            [c["cost"] for c in relevant_candidates], total_budget, target_count
        )
        if feasible_rel_count >= min(eff_min, target_count):
            selection_pool = relevant_candidates
        else:
            selection_pool = candidates

        primary_bundle = self._select_bundle(
            candidates=selection_pool,
            total_budget=total_budget,
            target_count=target_count,
            min_count=eff_min,
            max_count=eff_max,
            tier_diversity=tier_diversity,
            diversity_weight=div_w,
        )

        primary_plan = self._format_plan(
            bundle=primary_bundle,
            total_budget=total_budget,
            objective=norm_objective,
            tier_diversity=tier_diversity,
            diversity_weight=div_w,
            plan_label="Primary Optimized Campaign",
        )

        if primary_plan["selected_count"] < target_count:
            warnings.append(
                f"Selected {primary_plan['selected_count']} of {target_count} requested influencers "
                "due to total budget and eligibility constraints."
            )
        if primary_plan["selected_count"] < eff_min:
            warnings.append(
                f"Minimum requested count ({eff_min}) could not be satisfied within ₹{total_budget:,.2f}."
            )

        alternatives: List[Dict[str, Any]] = []
        if include_alternatives and len(selection_pool) > len(primary_bundle) and primary_bundle:
            # Alternative 1: Anchor-rotated diverse combination excluding top primary creator
            top_anchor_id = primary_bundle[0]["rec"]["influencer_id"]
            alt1_bundle = self._select_bundle(
                candidates=selection_pool,
                total_budget=total_budget,
                target_count=target_count,
                min_count=eff_min,
                max_count=eff_max,
                tier_diversity=True,
                diversity_weight=max(0.35, div_w),
                excluded_ids={top_anchor_id},
            )
            primary_ids = {s["rec"]["influencer_id"] for s in primary_bundle}
            if alt1_bundle and {s["rec"]["influencer_id"] for s in alt1_bundle} != primary_ids:
                alternatives.append(
                    self._format_plan(
                        bundle=alt1_bundle,
                        total_budget=total_budget,
                        objective=norm_objective,
                        tier_diversity=True,
                        diversity_weight=max(0.35, div_w),
                        plan_label="Alternative 1: Diversified Roster (Without Primary Anchor)",
                    )
                )

            # Alternative 2: Budget-spread / balanced perspective (reusing precomputed predictor stats)
            alt_obj = (
                "balanced_campaign"
                if norm_objective != "balanced_campaign"
                else "maximum_engagement"
            )
            alt_candidates = self._rescore_objective(selection_pool, alt_obj)
            alt2_bundle = self._select_bundle(
                candidates=alt_candidates,
                total_budget=total_budget,
                target_count=min(eff_max, target_count + (1 if target_count < eff_max else 0)),
                min_count=eff_min,
                max_count=eff_max,
                tier_diversity=tier_diversity,
                diversity_weight=div_w,
            )
            seen_alt_sets = [primary_ids] + [
                {a["influencer_id"] for a in alt["influencer_allocations"]}
                for alt in alternatives
            ]
            alt2_ids = {s["rec"]["influencer_id"] for s in alt2_bundle}
            if alt2_bundle and alt2_ids not in seen_alt_sets:
                alternatives.append(
                    self._format_plan(
                        bundle=alt2_bundle,
                        total_budget=total_budget,
                        objective=alt_obj,
                        tier_diversity=tier_diversity,
                        diversity_weight=div_w,
                        plan_label=f"Alternative 2: {alt_obj.replace('_', ' ').title()} Mix",
                    )
                )

        tier_desc = ", ".join(f"{cnt} {t}" for t, cnt in sorted(primary_plan["tier_distribution"].items()))
        plan_explanation = (
            f"Optimized {primary_plan['selected_count']} creators ({tier_desc}) for '{norm_objective}' "
            f"allocating ₹{primary_plan['total_allocated_budget']:,.2f} of ₹{total_budget:,.2f} "
            f"({primary_plan['budget_utilization_pct']}% utilization, ₹{primary_plan['remaining_budget']:,.2f} unallocated)."
        )

        return {
            "status": "optimized" if primary_plan["selected_count"] > 0 else "no_feasible_combination",
            "candidate_source": source_norm,
            "product": enriched_prod.get("product_name"),
            "category": enriched_prod.get("product_category"),
            "campaign_objective": norm_objective,
            "requested_influencer_count": target_count,
            "min_influencers": eff_min,
            "max_influencers": eff_max,
            "selected_count": primary_plan["selected_count"],
            "total_budget": primary_plan["total_budget"],
            "total_allocated_budget": primary_plan["total_allocated_budget"],
            "remaining_budget": primary_plan["remaining_budget"],
            "budget_utilization_pct": primary_plan["budget_utilization_pct"],
            "objective_score": primary_plan["objective_score"],
            "tier_distribution": primary_plan["tier_distribution"],
            "plan_explanation": plan_explanation,
            "trust_warnings": primary_plan["trust_warnings"],
            "warnings": warnings,
            "influencer_allocations": primary_plan["influencer_allocations"],
            "estimated_campaign_metrics": primary_plan["estimated_campaign_metrics"],
            "alternative_combinations": alternatives,
            "evaluated_candidates_count": len(candidates),
        }
