"""Fraud & Anomaly Pattern Detector for DealSense AI.

Combines three complementary signals suited to the 1,200-record creator schema:
1. Tier-normalized robust outlier detection (Median & MAD per follower_tier)
   on engagement rate, comment-to-like ratio, view-to-follower ratio, and
   view-to-like ratio.
2. Unsupervised IsolationForest over dimensionless engagement/reach ratios
   (excluding synthetic proxy targets) to detect unusual multi-metric patterns.
3. Deterministic consistency rules (bot estimate thresholds, ER formula
   divergence, extreme comment ratios).

Governance Rule:
Outputs highlight statistical anomalies and patterns warranting manual review;
they NEVER claim definitive fake-account status or fraud.
"""

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from sklearn.ensemble import IsolationForest

from ai_engine.intelligence.engagement_analyzer import TIER_BENCHMARKS

ANOMALY_DISCLAIMER = (
    "Statistical anomaly signals highlight unusual metric patterns for manual "
    "review and do not prove fake followers or fraudulent activity."
)
_MAX_FEATURE_VALUE = 1_000_000.0
_MAX_ROBUST_Z = 1_000_000.0


def _safe_non_negative_float(val: Any) -> Optional[float]:
    """Parses a finite, non-negative numeric metric; rejects negative, NaN, inf, or booleans."""
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num < 0.0:
        return None
    return num


def _safe_ratio(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if numerator is None or denominator is None or denominator <= 0.0:
        return None
    ratio = numerator / denominator
    return ratio if math.isfinite(ratio) else None


def _record_sort_key(record: Dict[str, Any]) -> Tuple[Any, ...]:
    """Deterministic key ensuring fit() statistics and IsolationForest do not depend on input order."""
    return (
        str(record.get("influencer_id") or ""),
        str(record.get("instagram_handle") or ""),
        str(record.get("content_niche") or ""),
        str(record.get("follower_tier") or ""),
        _safe_non_negative_float(record.get("followers")) or 0.0,
        _safe_non_negative_float(record.get("average_likes")) or 0.0,
        _safe_non_negative_float(record.get("average_comments")) or 0.0,
        _safe_non_negative_float(record.get("average_views")) or 0.0,
        _safe_non_negative_float(record.get("engagement_rate")) or 0.0,
    )


def _compute_ratios(record: Dict[str, Any]) -> Dict[str, Optional[float]]:
    followers = _safe_non_negative_float(record.get("followers")) or 0.0
    er = _safe_non_negative_float(record.get("engagement_rate"))
    reported_er = _safe_non_negative_float(record.get("reported_engagement_rate"))
    likes = _safe_non_negative_float(record.get("average_likes"))
    comments = _safe_non_negative_float(record.get("average_comments"))
    views = _safe_non_negative_float(record.get("average_views"))
    raw_tier = record.get("follower_tier")
    tier = (str(raw_tier).strip().lower() if raw_tier is not None else "") or "micro"
    benchmark = TIER_BENCHMARKS.get(tier, 3.0)

    likes_per_follower = _safe_ratio(likes, followers)
    comments_per_follower = _safe_ratio(comments, followers)
    calc_er = None
    if likes_per_follower is not None and comments_per_follower is not None:
        raw_calc = _safe_non_negative_float((likes_per_follower + comments_per_follower) * 100.0)
        if raw_calc is not None:
            calc_er = round(raw_calc, 2) if raw_calc <= _MAX_FEATURE_VALUE else raw_calc

    compare_er = reported_er if reported_er is not None else er
    eff_er = calc_er if calc_er is not None else compare_er

    er_ratio = _safe_ratio(eff_er, benchmark)
    comment_to_like = _safe_ratio(comments, likes)
    view_to_follower = _safe_ratio(views, followers)
    view_to_like = _safe_ratio(views, likes)
    if compare_er is not None and calc_er is not None and compare_er > 0.0:
        er_rel_diff = _safe_ratio(abs(compare_er - calc_er), max(compare_er, 0.01))
    elif calc_er is not None:
        er_rel_diff = 0.0
    else:
        er_rel_diff = None

    return {
        "followers": followers,
        "tier": tier,
        "er": eff_er,
        "reported_er": compare_er,
        "calc_er": calc_er,
        "er_ratio": er_ratio,
        "comment_to_like": comment_to_like,
        "view_to_follower": view_to_follower,
        "view_to_like": view_to_like,
        "er_rel_diff": er_rel_diff,
    }


def _median_and_mad(values: Sequence[float]) -> Dict[str, float]:
    finite_values = sorted(float(value) for value in values if math.isfinite(float(value)))
    if not finite_values:
        return {"median": 0.0, "mad": 0.0}

    def finite_median(ordered: Sequence[float]) -> float:
        middle = len(ordered) // 2
        if len(ordered) % 2:
            return ordered[middle]
        return ordered[middle - 1] / 2.0 + ordered[middle] / 2.0

    med = finite_median(finite_values)
    devs = sorted(abs(value - med) for value in finite_values)
    mad = finite_median(devs)
    return {"median": med, "mad": mad}


def _robust_z(value: Optional[float], stats: Dict[str, float]) -> Optional[float]:
    median = stats["median"]
    mad = stats["mad"]
    if (
        value is None
        or not math.isfinite(value)
        or not math.isfinite(median)
        or not math.isfinite(mad)
        or mad <= 1e-9
    ):
        return None
    difference = value - median
    z_score = 0.6745 * difference / mad
    if not math.isfinite(z_score):
        z_score = math.copysign(_MAX_ROBUST_Z, difference)
    return round(max(-_MAX_ROBUST_Z, min(_MAX_ROBUST_Z, z_score)), 2)


class InfluencerAnomalyDetector:
    """Dataset-calibrated anomaly and bot-pattern detector (unsupervised + robust stats)."""

    def __init__(self, contamination: float = 0.10, random_state: int = 42):
        self.contamination = contamination
        self.random_state = random_state
        self.tier_stats: Dict[str, Dict[str, Dict[str, float]]] = {}
        self.global_stats: Dict[str, Dict[str, float]] = {}
        self.iso_forest: Optional[IsolationForest] = None

    def fit(self, records: Sequence[Dict[str, Any]]) -> "InfluencerAnomalyDetector":
        ordered_records = sorted(records, key=_record_sort_key)
        metrics_by_tier: Dict[str, Dict[str, List[float]]] = {}
        global_metrics: Dict[str, List[float]] = {
            "er": [],
            "comment_to_like": [],
            "view_to_follower": [],
            "view_to_like": [],
        }

        parsed_rows = []
        for rec in ordered_records:
            r = _compute_ratios(rec)
            parsed_rows.append(r)
            tier = r["tier"]
            t_bucket = metrics_by_tier.setdefault(
                tier,
                {"er": [], "comment_to_like": [], "view_to_follower": [], "view_to_like": []},
            )
            for key in ("er", "comment_to_like", "view_to_follower", "view_to_like"):
                if r[key] is not None:
                    t_bucket[key].append(float(r[key]))
                    global_metrics[key].append(float(r[key]))

        self.global_stats = {k: _median_and_mad(v) for k, v in global_metrics.items()}
        self.tier_stats = {
            tier: {k: _median_and_mad(v) if len(v) >= 5 else self.global_stats[k] for k, v in m.items()}
            for tier, m in metrics_by_tier.items()
        }

        # Fit unsupervised IsolationForest on dimensionless behavioral ratios when pool >= 20
        if len(parsed_rows) >= 20:
            X = np.array([self._feature_vector(r) for r in parsed_rows], dtype=float)
            self.iso_forest = IsolationForest(
                n_estimators=100,
                contamination=self.contamination,
                random_state=self.random_state,
            )
            self.iso_forest.fit(X)
        else:
            self.iso_forest = None

        return self

    def _feature_vector(self, ratios: Dict[str, Optional[float]]) -> List[float]:
        tier = ratios["tier"]
        t_stats = self.tier_stats.get(tier, self.global_stats)
        med_c2l = t_stats.get("comment_to_like", {}).get("median", 0.04) or 0.04
        med_v2f = t_stats.get("view_to_follower", {}).get("median", 0.08) or 0.08

        log_fol = math.log10(max(1.0, float(ratios["followers"] or 1.0)))
        er_ratio = float(ratios["er_ratio"]) if ratios["er_ratio"] is not None else 1.0
        c2l = float(ratios["comment_to_like"]) if ratios["comment_to_like"] is not None else med_c2l
        v2f = float(ratios["view_to_follower"]) if ratios["view_to_follower"] is not None else med_v2f
        er_diff = float(ratios["er_rel_diff"] or 0.0)

        def bounded(value: float) -> float:
            if not math.isfinite(value):
                return 0.0
            return max(-_MAX_FEATURE_VALUE, min(_MAX_FEATURE_VALUE, value))

        return [bounded(value) for value in (log_fol, er_ratio, c2l, v2f, er_diff)]

    def analyze(self, influencer: Dict[str, Any]) -> Dict[str, Any]:
        ratios = _compute_ratios(influencer)
        iso_decision: Optional[float] = None
        if self.iso_forest is not None:
            vec = np.array([self._feature_vector(ratios)], dtype=float)
            decision = float(self.iso_forest.decision_function(vec)[0])
            iso_decision = decision if math.isfinite(decision) else None
        return self._analyze_from_ratios(influencer, ratios, iso_decision)

    def analyze_batch(self, records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Scores a sequence of influencers using a single vectorized IsolationForest pass."""
        if not records:
            return []
        ratios_list = [_compute_ratios(rec) for rec in records]
        if self.iso_forest is not None:
            X = np.array([self._feature_vector(r) for r in ratios_list], dtype=float)
            decisions = self.iso_forest.decision_function(X)
            iso_decisions: List[Optional[float]] = [
                float(d) if math.isfinite(float(d)) else None for d in decisions
            ]
        else:
            iso_decisions = [None] * len(records)
        return [
            self._analyze_from_ratios(rec, ratios, dec)
            for rec, ratios, dec in zip(records, ratios_list, iso_decisions)
        ]

    def _analyze_from_ratios(
        self,
        influencer: Dict[str, Any],
        ratios: Dict[str, Optional[float]],
        iso_decision: Optional[float],
    ) -> Dict[str, Any]:
        tier = ratios["tier"]
        t_stats = self.tier_stats.get(tier, self.global_stats)

        suspicious_patterns: List[str] = []
        risk_score = 0.0

        # 1. Non-organic audience estimate rules
        raw_fake = _safe_non_negative_float(influencer.get("fake_followers_pct"))
        if raw_fake is not None:
            fake_disp = round(raw_fake, 2) if raw_fake <= _MAX_FEATURE_VALUE else raw_fake
            if raw_fake > 25.0:
                risk_score += 45.0
                suspicious_patterns.append(
                    f"Elevated non-organic follower estimate ({fake_disp}%); metrics warranting manual review"
                )
            elif raw_fake > 12.0:
                risk_score += 20.0
                suspicious_patterns.append(
                    f"Moderate non-organic follower indicator ({fake_disp}%); metrics warranting manual review"
                )

        # 2. Reported vs calculated ER divergence (calibrated without stacking)
        er_penalty = 0.0
        rel_diff = ratios["er_rel_diff"]
        if rel_diff is not None and rel_diff > 0.15:
            rep_disp = ratios["reported_er"] if ratios["reported_er"] is not None else ratios["er"]
            calc_disp = ratios["calc_er"]
            rep_str = f"{round(rep_disp, 2):.2f}" if (rep_disp is not None and rep_disp <= _MAX_FEATURE_VALUE) else str(rep_disp)
            calc_str = f"{round(calc_disp, 2):.2f}" if (calc_disp is not None and calc_disp <= _MAX_FEATURE_VALUE) else str(calc_disp)
            if rel_diff > 0.45:
                er_penalty = 15.0
            elif rel_diff > 0.30:
                er_penalty = 10.0
            else:
                er_penalty = 6.0
            risk_score += er_penalty
            suspicious_patterns.append(
                f"Reported ER ({rep_str}%) differs from calculated ER ({calc_str}%); metrics warranting manual review"
            )

        # 3. Comment-to-like ratio bounds (neutral manual-review thresholds)
        c2l = ratios["comment_to_like"]
        c2l_penalty = 0.0
        if c2l is not None:
            c2l_str = f"{round(c2l, 4):.4f}" if c2l <= _MAX_FEATURE_VALUE else str(c2l)
            if c2l < 0.0005:
                c2l_penalty = 14.0
                risk_score += c2l_penalty
                suspicious_patterns.append(
                    f"Very low comment-to-like ratio ({c2l_str} < 0.0005); metrics warranting manual review"
                )
            elif c2l < 0.002:
                c2l_penalty = 6.0
                risk_score += c2l_penalty
                suspicious_patterns.append(
                    f"Low comment-to-like ratio ({c2l_str}); metrics warranting manual review"
                )
            elif c2l > 0.25:
                c2l_penalty = 12.0
                risk_score += c2l_penalty
                suspicious_patterns.append(
                    f"Elevated comment-to-like ratio ({c2l_str} > 0.25); metrics warranting manual review"
                )

        z_er = _robust_z(ratios["er"], t_stats.get("er", {"median": 0.0, "mad": 0.0})) if t_stats else None
        z_c2l = _robust_z(c2l, t_stats.get("comment_to_like", {"median": 0.0, "mad": 0.0})) if t_stats else None
        z_v2f = (
            _robust_z(ratios["view_to_follower"], t_stats.get("view_to_follower", {"median": 0.0, "mad": 0.0}))
            if t_stats
            else None
        )
        z_v2l = (
            _robust_z(ratios["view_to_like"], t_stats.get("view_to_like", {"median": 0.0, "mad": 0.0}))
            if t_stats
            else None
        )

        # Skip z-axis penalties already scored via explicit deterministic rules to avoid double-stacking.
        outlier_axes = []
        for axis_name, z_val, already_penalized in (
            ("engagement rate", z_er, er_penalty > 0.0),
            ("comment-to-like ratio", z_c2l, c2l_penalty > 0.0),
            ("view-to-follower ratio", z_v2f, False),
            ("view-to-like ratio", z_v2l, False),
        ):
            if not already_penalized and z_val is not None and abs(z_val) > 3.0:
                outlier_axes.append(f"{axis_name} (z={z_val:+.1f})")

        z_penalty = 0.0
        if outlier_axes:
            z_penalty = min(22.0, 11.0 * len(outlier_axes))
            suspicious_patterns.append(
                f"Statistical outlier vs. {tier} peers on: {', '.join(outlier_axes)}"
            )

        # 4. Unsupervised IsolationForest multivariate check (non-stacking with z-score penalty)
        has_behavioral_evidence = ratios["followers"] > 0.0 and any(
            ratios[k] is not None for k in ("er_ratio", "comment_to_like", "view_to_follower")
        )
        iso_outlier = False
        iso_score: Optional[float] = None
        iso_penalty = 0.0
        if iso_decision is not None and has_behavioral_evidence:
            iso_score = round(iso_decision, 4)
            if iso_decision < 0.0:
                iso_outlier = True
                iso_penalty = min(20.0, abs(iso_decision) * 120.0 + 6.0)
                suspicious_patterns.append(
                    "Multivariate behavioral pattern deviates from peer distribution (IsolationForest)"
                )

        if z_penalty > 0.0 or iso_penalty > 0.0:
            risk_score += min(25.0, max(z_penalty, iso_penalty) + 0.25 * min(z_penalty, iso_penalty))

        bounded_risk = round(min(100.0, max(0.0, risk_score)), 1)
        if bounded_risk >= 55.0:
            status = "High Review Priority"
        elif bounded_risk >= 25.0:
            status = "Minor Statistical Deviation"
        else:
            status = "Normal Pattern"

        return {
            "anomaly_risk_score": bounded_risk,
            "anomaly_status": status,
            "suspicious_patterns": suspicious_patterns,
            "statistical_signals": {
                "tier_robust_z": {
                    "engagement_rate": z_er,
                    "comment_to_like_ratio": z_c2l,
                    "view_to_follower_ratio": z_v2f,
                    "view_to_like_ratio": z_v2l,
                },
                "isolation_forest_outlier": iso_outlier,
                "isolation_forest_score": iso_score,
            },
            "disclaimer": ANOMALY_DISCLAIMER,
        }


def detect_influencer_anomalies(
    influencer: Dict[str, Any],
    detector: Optional[InfluencerAnomalyDetector] = None,
) -> Dict[str, Any]:
    """Convenience wrapper for single-profile anomaly evaluation."""
    active = detector if detector is not None else InfluencerAnomalyDetector()
    return active.analyze(influencer)
