import json
import os
import math
import joblib
from typing import Dict, Any, List, Tuple
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import root_mean_squared_error, mean_absolute_error, r2_score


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


def extract_features(record: Dict[str, Any]) -> List[float]:
    followers = max(1, int(record.get("followers", 0)))
    log_followers = math.log10(followers)
    er = float(record.get("engagement_rate", 0.0) or 0.0)
    fake_pct = float(record.get("fake_followers_pct", 0.0) or 0.0)
    has_likes = 1.0 if record.get("average_likes") is not None else 0.0
    has_comments = 1.0 if record.get("average_comments") is not None else 0.0
    has_views = 1.0 if record.get("average_views") is not None else 0.0
    has_demographics = 1.0 if record.get("audience_age") is not None else 0.0
    num_collabs = float(len(record.get("previous_brand_collaborations", [])))
    is_verified = 1.0 if record.get("verified", False) else 0.0
    interest_count = float(len(record.get("audience_interests", [])))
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


def train_score_predictor(
    dataset_path: str = "data/processed/unified_influencers.json",
    artifacts_dir: str = "models/artifacts",
    report_path: str = "models/evaluation_report.json"
) -> Dict[str, Any]:
    """Legacy entrypoint guarded to block synthetic proxy-label retraining."""
    os.makedirs(artifacts_dir, exist_ok=True)
    os.makedirs(os.path.dirname(report_path), exist_ok=True)

    with open(dataset_path, "r", encoding="utf-8") as f:
        records = json.load(f)

    real_records = [r for r in records if r.get("data_source_type") == "REAL"]
    if not real_records:
        warning = "No real records found – legacy trainer skipped to prevent proxy-label leakage."
        report_data = {
            "status": "TRAINING_SKIPPED_SYNTHETIC_ONLY",
            "warning": warning,
            "dataset_samples": len(records),
            "train_samples": 0,
            "test_samples": 0,
        }
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2)
        print(warning)
        return report_data

    X_raw = []
    y_raw = []
    for r in real_records:
        if r.get("campaign_success_score") is not None:
            X_raw.append(extract_features(r))
            y_raw.append(float(r["campaign_success_score"]))

    if not X_raw:
        warning = "Real records lack 'campaign_success_score' target – training skipped."
        report_data = {
            "status": "TRAINING_SKIPPED_NO_REAL_TARGET",
            "warning": warning,
            "dataset_samples": len(real_records),
            "train_samples": 0,
            "test_samples": 0,
        }
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2)
        print(warning)
        return report_data

    X = np.array(X_raw)
    y = np.array(y_raw)

    print(f"Dataset loaded: {X.shape[0]} samples with {X.shape[1]} features.")

    # Train / Test split: 80% train, 20% test (strict separation to prevent data leakage)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42
    )

    # Standardize features (fitted strictly on X_train only)
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    # Candidate Models
    models = {
        "RidgeRegression": Ridge(alpha=1.0),
        "GradientBoostingRegressor": GradientBoostingRegressor(
            n_estimators=120, max_depth=4, learning_rate=0.08, random_state=42
        ),
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=100, max_depth=6, random_state=42
        )
    }

    results = {}
    best_model_name = None
    best_r2 = -float("inf")
    trained_models = {}

    for name, model in models.items():
        model.fit(X_train_scaled, y_train)
        y_pred = model.predict(X_test_scaled)

        rmse = float(root_mean_squared_error(y_test, y_pred))
        mae = float(mean_absolute_error(y_test, y_pred))
        r2 = float(r2_score(y_test, y_pred))

        results[name] = {
            "RMSE": round(rmse, 4),
            "MAE": round(mae, 4),
            "R2": round(r2, 4)
        }
        trained_models[name] = model

        print(f"Model: {name} | RMSE: {rmse:.4f} | MAE: {mae:.4f} | R²: {r2:.4f}")

        if r2 > best_r2:
            best_r2 = r2
            best_model_name = name

    best_model = trained_models[best_model_name]
    print(f"\nBest Model Selected: {best_model_name} with R² = {best_r2:.4f}")

    # Feature Importance for Explainability
    if hasattr(best_model, "feature_importances_"):
        importances = dict(zip(FEATURE_COLUMNS, [round(float(v), 4) for v in best_model.feature_importances_]))
    elif hasattr(best_model, "coef_"):
        importances = dict(zip(FEATURE_COLUMNS, [round(float(v), 4) for v in best_model.coef_]))
    else:
        importances = {}

    # Extract historical brand-creator relationships
    brand_sponsorship_index = {}
    for r in records:
        handle = r.get("instagram_handle")
        brands = r.get("previous_brand_collaborations", [])
        for b in brands:
            if b not in brand_sponsorship_index:
                brand_sponsorship_index[b] = []
            brand_sponsorship_index[b].append({
                "influencer_id": r.get("influencer_id"),
                "handle": handle,
                "niche": r.get("content_niche"),
                "er": r.get("engagement_rate")
            })

    # Save artifacts
    predictor_artifact_path = os.path.join(artifacts_dir, "score_predictor.joblib")
    scaler_artifact_path = os.path.join(artifacts_dir, "scaler.joblib")
    features_artifact_path = os.path.join(artifacts_dir, "feature_names.joblib")
    sponsors_artifact_path = os.path.join(artifacts_dir, "brand_sponsorship_index.joblib")

    joblib.dump(best_model, predictor_artifact_path)
    joblib.dump(scaler, scaler_artifact_path)
    joblib.dump(FEATURE_COLUMNS, features_artifact_path)
    joblib.dump(brand_sponsorship_index, sponsors_artifact_path)

    report_data = {
        "dataset_samples": len(records),
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "feature_count": len(FEATURE_COLUMNS),
        "feature_names": FEATURE_COLUMNS,
        "model_comparison": results,
        "selected_best_model": best_model_name,
        "best_model_metrics": results[best_model_name],
        "feature_importance": importances,
        "artifacts": {
            "predictor": predictor_artifact_path,
            "scaler": scaler_artifact_path,
            "features": features_artifact_path,
            "sponsorship_index": sponsors_artifact_path
        },
        "limitations": [
            "Dataset represents schema-aligned synthesized distributions reflecting Indian influencer tiers.",
            "Audience age/gender distributions are private Instagram insights and require manual verification when null.",
            "Collaboration prices are based on industry CPM/CPE rate cards and should be validated through direct quotation."
        ]
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)

    print(f"Saved artifacts and evaluation report to {report_path}")
    return report_data


if __name__ == "__main__":
    train_score_predictor()
