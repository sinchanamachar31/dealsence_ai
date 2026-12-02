import json
import os
import sys
from typing import Any, Dict

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import joblib
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from ai_engine.models.influencer_model import FEATURE_COLUMNS, extract_influencer_features


def train_influencer_performance_models(
    dataset_path: str = "ai_engine/datasets/processed/unified_influencers.json",
    artifacts_dir: str = "ai_engine/artifacts",
    report_path: str = "ai_engine/evaluation/model_training_report.json",
) -> Dict[str, Any]:
    """Train influencer performance models on real data only.

    Governance rules:
    1. Filter records where ``data_source_type == "REAL"``. If none exist, skip training.
    2. Require a real outcome field ``campaign_success_score``; never train on the
       synthetic proxy label ``influencer_performance_score``.
    3. Use a 70/15/15 train/validation/test split and fit scaling strictly on train data.
    4. Select the best model on validation R^2 and report held-out test metrics separately.
    """
    os.makedirs(artifacts_dir, exist_ok=True)
    report_dir = os.path.dirname(report_path)
    if report_dir:
        os.makedirs(report_dir, exist_ok=True)

    with open(dataset_path, "r", encoding="utf-8") as f:
        records = json.load(f)

    real_records = [r for r in records if r.get("data_source_type") == "REAL"]
    if not real_records:
        warning = "No real records found – training skipped. Dataset contains only synthetic data."
        report = {
            "status": "TRAINING_SKIPPED_SYNTHETIC_ONLY",
            "warning": warning,
            "train_samples": 0,
            "validation_samples": 0,
            "test_samples": 0,
        }
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(warning)
        return report

    labeled_real = [r for r in real_records if r.get("campaign_success_score") is not None]
    if not labeled_real:
        warning = "Real records lack 'campaign_success_score' target – training skipped."
        report = {
            "status": "TRAINING_SKIPPED_NO_REAL_TARGET",
            "warning": warning,
            "real_records_found": len(real_records),
            "train_samples": 0,
            "validation_samples": 0,
            "test_samples": 0,
        }
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(warning)
        return report

    X = np.array([extract_influencer_features(r) for r in labeled_real])
    y = np.array([float(r["campaign_success_score"]) for r in labeled_real])
    print(f"Loaded {X.shape[0]} real samples with {X.shape[1]} features for training.")

    X_train_full, X_val_test, y_train_full, y_val_test = train_test_split(
        X, y, test_size=0.30, random_state=42
    )
    X_val, X_test, y_val, y_test = train_test_split(
        X_val_test, y_val_test, test_size=0.50, random_state=42
    )

    scaler = StandardScaler()
    X_train = scaler.fit_transform(X_train_full)
    X_val_scaled = scaler.transform(X_val)
    X_test_scaled = scaler.transform(X_test)

    candidate_models = {
        "RidgeRegression": Ridge(alpha=1.0),
        "GradientBoostingRegressor": GradientBoostingRegressor(
            n_estimators=120, max_depth=4, learning_rate=0.08, random_state=42
        ),
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=100, max_depth=6, random_state=42
        ),
    }

    metrics_comparison: Dict[str, Dict[str, float]] = {}
    best_name = ""
    best_r2 = -float("inf")
    trained_instances: Dict[str, Any] = {}

    for name, model in candidate_models.items():
        model.fit(X_train, y_train_full)
        y_pred_val = model.predict(X_val_scaled)
        rmse = float(root_mean_squared_error(y_val, y_pred_val))
        mae = float(mean_absolute_error(y_val, y_pred_val))
        r2 = float(r2_score(y_val, y_pred_val))
        metrics_comparison[name] = {"RMSE": round(rmse, 4), "MAE": round(mae, 4), "R2": round(r2, 4)}
        trained_instances[name] = model
        print(f"Model: {name} | Val RMSE: {rmse:.4f} | Val MAE: {mae:.4f} | Val R^2: {r2:.4f}")
        if r2 > best_r2:
            best_r2 = r2
            best_name = name

    best_model = trained_instances[best_name]
    y_pred_test = best_model.predict(X_test_scaled)
    test_rmse = float(root_mean_squared_error(y_test, y_pred_test))
    test_mae = float(mean_absolute_error(y_test, y_pred_test))
    test_r2 = float(r2_score(y_test, y_pred_test))
    metrics_comparison[best_name].update({
        "Test_RMSE": round(test_rmse, 4),
        "Test_MAE": round(test_mae, 4),
        "Test_R2": round(test_r2, 4),
    })

    if hasattr(best_model, "feature_importances_"):
        importances = dict(zip(FEATURE_COLUMNS, [round(float(v), 4) for v in best_model.feature_importances_]))
    else:
        importances = {}

    predictor_path = os.path.join(artifacts_dir, "score_predictor.joblib")
    scaler_path = os.path.join(artifacts_dir, "scaler.joblib")
    features_path = os.path.join(artifacts_dir, "feature_names.joblib")
    joblib.dump(best_model, predictor_path)
    joblib.dump(scaler, scaler_path)
    joblib.dump(FEATURE_COLUMNS, features_path)

    report = {
        "train_samples": len(X_train),
        "validation_samples": len(X_val),
        "test_samples": len(X_test),
        "feature_count": len(FEATURE_COLUMNS),
        "model_comparison": metrics_comparison,
        "selected_best_model": best_name,
        "best_validation_R2": round(best_r2, 4),
        "feature_importances": importances,
        "saved_artifacts": {
            "model": predictor_path,
            "scaler": scaler_path,
            "features": features_path,
        },
    }
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"Training complete. Report written to {report_path}")
    return report


if __name__ == "__main__":
    train_influencer_performance_models()
