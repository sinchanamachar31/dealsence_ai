from typing import Dict, Any
from ai_engine.prediction.campaign_predictor import CampaignPerformancePredictor


class CampaignOutcomeModel:
    """Wrapper class encapsulating campaign performance predictions and heuristics."""
    def __init__(self):
        self.predictor = CampaignPerformancePredictor()

    def predict(self, influencer: Dict[str, Any], budget: float = 50000.0) -> Dict[str, Any]:
        return self.predictor.predict_campaign_performance(influencer, campaign_budget=budget)
