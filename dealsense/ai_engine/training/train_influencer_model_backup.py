import json
import os
from typing import Dict, Any


sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import joblib
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import root_mean_squared_error, mean_absolute_error, r2_score

from ai_engine.models.influencer_model import extract_influencer_features, FEATURE_COLUMNS


def train_influencer_performance_models(
    dataset_path: str = "ai_engine/datasets/processed/unified_influencers.json",
    artifacts_dir: str = "ai_engine/artifacts",
    report_path: str = "ai_engine/evaluation/model_training_report.json"
) -> Dict[str, Any]:
    """Train influencer performance models on *real* data only.

    Updated behavior:
    1️⃣ Filter records where ``data_source_type == "REAL"``. If none, skip training and emit a warning.
    2️⃣ Require a ``campaign_success_score`` field as the target; otherwise skip.
    3️⃣ Perform a 70/15/15 split (train/validation/test).
    4️⃣ Train candidate models and select the best based on validation R².
    5️⃣ Persist artifacts and a detailed report.
    """
    # Ensure output directories exist
    os.makedirs(artifacts_dir, exist_ok=True)
    os.makedirs(os.path.dirname(report_path), exist_ok=True)

    # Load dataset
    with open(dataset_path, "r", encoding="utf-8") as f:
        records = json.load(f)

    # Filter for real data only
    real_records = [r for r in records if r.get("data_source_type") == "REAL"]
    if not real_records:
        warning = "No real records found – training skipped. Dataset contains only synthetic data."
        report = {"warning": warning, "train_samples": 0, "test_samples": 0}
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(warning)
        return report

    # Verify target field exists
    if not any("campaign_success_score" in r for r in real_records):
        warning = "Real records lack 'campaign_success_score' target – training skipped."
        report = {"warning": warning, "train_samples": 0, "test_samples": 0}
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(warning)
        return report

    # Prepare feature matrix and target vector
    X_list = []
    y_list = []
    for r in real_records:
        if "campaign_success_score" in r:
            X_list.append(extract_influencer_features(r))
            y_list.append(float(r["campaign_success_score"]))
    X = np.array(X_list)
    y = np.array(y_list)
    print(f"Loaded {X.shape[0]} real samples with {X.shape[1]} features for training.")

    # 70/15/15 split
    X_train_full, X_val_test, y_train_full, y_val_test = train_test_split(
        X, y, test_size=0.30, random_state=42
    )
    X_val, X_test, y_val, y_test = train_test_split(
        X_val_test, y_val_test, test_size=0.50, random_state=42
    )

    # Standardize based on training data only
    scaler = StandardScaler()
    X_train = scaler.fit_transform(X_train_full)
    X_val_scaled = scaler.transform(X_val)
    X_test_scaled = scaler.transform(X_test)

    # Candidate models
    candidate_models = {
        "RidgeRegression": Ridge(alpha=1.0),
        "GradientBoostingRegressor": GradientBoostingRegressor(
            n_estimators=120, max_depth=4, learning_rate=0.08, random_state=42
        ),
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=100, max_depth=6, random_state=42
        ),
    }

    metrics_comparison = {}
    best_name = None
    best_r2 = -float("inf")
    trained_instances = {}

    for name, model in candidate_models.items():
        model.fit(X_train, y_train_full)
        y_pred_val = model.predict(X_val_scaled)
        rmse = float(root_mean_squared_error(y_val, y_pred_val))
        mae = float(mean_absolute_error(y_val, y_pred_val))
        r2 = float(r2_score(y_val, y_pred_val))
        metrics_comparison[name] = {"RMSE": round(rmse, 4), "MAE": round(mae, 4), "R2": round(r2, 4)}
        trained_instances[name] = model
        print(f"Model: {name} | Val RMSE: {rmse:.4f} | Val MAE: {mae:.4f} | Val R²: {r2:.4f}")
        if r2 > best_r2:
            best_r2 = r2
            best_name = name

    best_model = trained_instances[best_name]
    # Evaluate on test set
    y_pred_test = best_model.predict(X_test_scaled)
    test_rmse = float(root_mean_squared_error(y_test, y_pred_test))
    test_mae = float(mean_absolute_error(y_test, y_pred_test))
    test_r2 = float(r2_score(y_test, y_pred_test))
    metrics_comparison[best_name].update({
        "Test_RMSE": round(test_rmse, 4),
        "Test_MAE": round(test_mae, 4),
        "Test_R2": round(test_r2, 4),
    })

    # Save artifacts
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

    dataset_path: str = "ai_engine/datasets/processed/unified_influencers.json",
    artifacts_dir: str = "ai_engine/artifacts",
    report_path: str = "ai_engine/evaluation/model_training_report.json"
) -> Dict[str, Any]:
    """Train influencer performance models on *real* data only.

    Updated behavior:
    1️⃣ Filter records where ``data_source_type == "REAL"``. If none, skip training and emit a warning.
    2️⃣ Require a ``campaign_success_score`` field as the target; otherwise skip.
    3️⃣ Perform a 70/15/15 split (train/validation/test).
    4️⃣ Train candidate models and select the best based on validation R².
    5️⃣ Persist artifacts and a detailed report.
    """

    dataset_path: str = "ai_engine/datasets/processed/unified_influencers.json",
    artifacts_dir: str = "ai_engine/artifacts",
    report_path: str = "ai_engine/evaluation/model_training_report.json"
) -> Dict[str, Any]:
    """Train influencer performance models on *real* data only.

    Updated behavior:
    1️⃣ Filter records with ``data_source_type == "REAL"``. If none, skip training and emit a warning.
    2️⃣ Require a ``campaign_success_score`` field as the target; otherwise skip.
    3️⃣ Perform a 70/15/15 split (train/validation/test) using ``train_test_split``.
    4️⃣ Train candidate models and select the best based on validation R².
    5️⃣ Persist artifacts and a detailed report.
    """

    dataset_path: str = "ai_engine/datasets/processed/unified_influencers.json",
    artifacts_dir: str = "ai_engine/artifacts",
    report_path: str = "ai_engine/evaluation/model_training_report.json"
) -> Dict[str, Any]:
    """Train influencer performance models on *real* data only.

    The original implementation used the synthetic ``influencer_performance_score``
    as the training target, which caused proxy‑label leakage (the model simply
    re‑learned the deterministic formula).  This revised version:

    1️⃣ Filters records whose ``data_source_type`` is ``"REAL"``.  If no real
        records are present, training is skipped and a warning is emitted.
    2️⃣ Introduces a **validation split** (70 % train, 15 % validation, 15 % test)
        to surface over‑fitting early.
    3️⃣ Uses the real outcome field ``campaign_success_score`` (placeholder –
        will be populated once true labels are available) as the target.  If the
        field is missing, training is again skipped.
    4️⃣ Persists the best model, scaler, feature list, and a detailed report.
    """
    dataset_path: str = "ai_engine/datasets/processed/unified_influencers.json",
    artifacts_dir: str = "ai_engine/artifacts",
    report_path: str = "ai_engine/evaluation/model_training_report.json"
) -> Dict[str, Any]:
    os.makedirs(artifacts_dir, exist_ok=True)
    os.makedirs(os.path.dirname(report_path), exist_ok=True)

    with open(dataset_path, "r", encoding="utf-8") as f:
        records = json.load(f)

    X_list = []
    y_list = []
    for r in records:
        if "influencer_performance_score" in r:
            X_list.append(extract_influencer_features(r))
            y_list.append(float(r["influencer_performance_score"]))

    X = np.array(X_list)
    y = np.array(y_list)

    print(f"Loaded {X.shape[0]} samples with {X.shape[1]} features for training.")

    # 70/15/15 split: first separate out 30% for validation+test, then split that equally
    X_train_full, X_val_test, y_train_full, y_val_test = train_test_split(
        X, y, test_size=0.30, random_state=42
    )
    X_val, X_test, y_val, y_test = train_test_split(
        X_val_test, y_val_test, test_size=0.50, random_state=42
    )

    # Standardize features (fit on training data only)
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train_full)
    X_val_scaled = scaler.transform(X_val)
    X_test_scaled = scaler.transform(X_test)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42
    )

    # Standardize features (fitted strictly on X_train only)
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    candidate_models = {
        "RidgeRegression": Ridge(alpha=1.0),
        "GradientBoostingRegressor": GradientBoostingRegressor(
            n_estimators=120, max_depth=4, learning_rate=0.08, random_state=42
        ),
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=100, max_depth=6, random_state=42
        )
    }

    metrics_comparison = {}
    best_name = None
    best_r2 = -float("inf")
    trained_instances = {}

    for name, model in candidate_models.items():
        model.fit(X_train_scaled, y_train)
        y_pred = model.predict(X_test_scaled)

        rmse = float(root_mean_squared_error(y_test, y_pred))
        mae = float(mean_absolute_error(y_test, y_pred))
        r2 = float(r2_score(y_test, y_pred))

        metrics_comparison[name] = {
            "RMSE": round(rmse, 4),
            "MAE": round(mae, 4),
            "R2": round(r2, 4)
        }
        trained_instances[name] = model

        print(f"Model: {name} | RMSE: {rmse:.4f} | MAE: {mae:.4f} | R²: {r2:.4f}")

        if r2 > best_r2:
            best_r2 = r2
            best_name = name

    best_model = trained_instances[best_name]
    print(f"\nBest Performing Model: {best_name} (R² = {best_r2:.4f})")

    # Feature importances
    if hasattr(best_model, "feature_importances_"):
        importances = dict(zip(FEATURE_COLUMNS, [round(float(v), 4) for v in best_model.feature_importances_]))
    else:
        importances = {}

    # Save artifacts
    predictor_path = os.path.join(artifacts_dir, "score_predictor.joblib")
    scaler_path = os.path.join(artifacts_dir, "scaler.joblib")
    features_path = os.path.join(artifacts_dir, "feature_names.joblib")

    joblib.dump(best_model, predictor_path)
    joblib.dump(scaler, scaler_path)
    joblib.dump(FEATURE_COLUMNS, features_path)

    report = {
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "feature_count": len(FEATURE_COLUMNS),
        "model_comparison": metrics_comparison,
        "selected_best_model": best_name,
        "best_metrics": metrics_comparison[best_name],
        "feature_importances": importances,
        "saved_artifacts": {
            "model": predictor_path,
            "scaler": scaler_path,
            "features": features_path
        }
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"Saved artifacts and model evaluation report to {report_path}")
    return report


if __name__ == "__main__":
    train_influencer_performance_models()
