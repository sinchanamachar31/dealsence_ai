import os
import math
import joblib
from typing import Dict, Any, List, Optional
import numpy as np

from ai_engine.path_utils import resolve_dealsense_path


FEATURE_COLUMNS = [
    "log_followers",
    "engagement_rate",
    "fake_followers_pct",
    "has_likes",
    "has_comments",
    "has_views",
    "has_demographics",
    "num_previous_collabs",
    "is_verified",
    "interest_count",
    "evidence_confidence_score"
]


def extract_influencer_features(record: Dict[str, Any]) -> List[float]:
    followers = max(1, int(record.get("followers", 0) or 1))
    log_followers = math.log10(followers)
    er = float(record.get("engagement_rate", 0.0) or 0.0)
    fake_pct = float(record.get("fake_followers_pct", 0.0) or 0.0)
    has_likes = 1.0 if record.get("average_likes") is not None else 0.0
    has_comments = 1.0 if record.get("average_comments") is not None else 0.0
    has_views = 1.0 if record.get("average_views") is not None else 0.0
    has_demographics = 1.0 if record.get("audience_age") is not None else 0.0
    num_collabs = float(len(record.get("previous_brand_collaborations", []) or []))
    is_verified = 1.0 if record.get("verified", False) else 0.0
    interest_count = float(len(record.get("audience_interests", []) or []))
    conf_score = float(record.get("evidence_confidence_score", 70.0))

    return [
        log_followers,
        er,
        fake_pct,
        has_likes,
        has_comments,
        has_views,
        has_demographics,
        num_collabs,
        is_verified,
        interest_count,
        conf_score
    ]


class InfluencerPerformanceModel:
    def __init__(
        self,
        model_path: Optional[str] = None,
        scaler_path: Optional[str] = None,
    ):
        self.model_path = resolve_dealsense_path(
            model_path,
            default_relative="ai_engine/artifacts/score_predictor.joblib",
            env_var="DEALSENSE_SCORE_MODEL_PATH",
        )
        self.scaler_path = resolve_dealsense_path(
            scaler_path,
            default_relative="ai_engine/artifacts/scaler.joblib",
            env_var="DEALSENSE_SCALER_PATH",
        )
        self.model = None
        self.scaler = None
        self.load()

    def load(self) -> bool:
        if os.path.exists(self.model_path) and os.path.exists(self.scaler_path):
            self.model = joblib.load(self.model_path)
            self.scaler = joblib.load(self.scaler_path)
            return True
        return False

    def predict_score(self, record: Dict[str, Any]) -> float:
        if not self.model or not self.scaler:
            if not self.load():
                return float(record.get("influencer_performance_score", 70.0))

        feat = extract_influencer_features(record)
        scaled_feat = self.scaler.transform([feat])
        pred = float(self.model.predict(scaled_feat)[0])
        return round(max(15.0, min(99.0, pred)), 2)
