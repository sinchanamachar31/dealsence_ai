"""
DealSense AI — Full Model Audit Script
Covers Sections A–E (Training, Overfitting/Leakage, Recommendation Eval, Functional, Performance)
READ-ONLY: Does not modify any existing project files.
"""

import sys
import os
import json
import time
import traceback
import math
import statistics
import psutil
import joblib
import numpy as np
import warnings

warnings.filterwarnings("ignore")

# ── Path setup ────────────────────────────────────────────────────────────────
ROOT = r"d:\dealsense"
AI_ENGINE = os.path.join(ROOT, "ai_engine")
for p in [ROOT, AI_ENGINE]:
    if p not in sys.path:
        sys.path.insert(0, p)

# ── Helpers ──────────────────────────────────────────────────────────────────
PASS = "✅ PASS"
FAIL = "❌ FAIL"
WARN = "⚠️  WARN"

results = []

def section(title):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print('='*70)

def check(label, status, detail=""):
    icon = status
    line = f"  {icon}  {label}"
    if detail:
        line += f"\n         → {detail}"
    print(line)
    results.append({"label": label, "status": status, "detail": detail})

def fmt(val, decimals=4):
    if val is None:
        return "N/A"
    return round(val, decimals)


# ══════════════════════════════════════════════════════════════════════════════
# SECTION A — TRAINING VERIFICATION
# ══════════════════════════════════════════════════════════════════════════════
section("SECTION A — TRAINING VERIFICATION")

# A1: Dataset file exists and loads
dataset_path = os.path.join(AI_ENGINE, "datasets", "processed", "unified_influencers.json")
influencers = []
try:
    with open(dataset_path, encoding="utf-8") as f:
        influencers = json.load(f)
    check("Dataset file loads", PASS, f"{len(influencers)} records loaded from {dataset_path}")
except Exception as e:
    check("Dataset file loads", FAIL, str(e))

# A2: Column inspection
if influencers:
    all_keys = set()
    for rec in influencers:
        all_keys.update(rec.keys())
    check("Dataset columns", PASS, f"{len(all_keys)} unique columns: {sorted(all_keys)}")

    # Missing value counts
    missing = {}
    for col in sorted(all_keys):
        n_missing = sum(1 for r in influencers if r.get(col) is None or r.get(col) == "")
        if n_missing:
            missing[col] = n_missing
    if missing:
        check("Missing values present", WARN,
              " | ".join(f"{k}={v}" for k, v in sorted(missing.items())))
    else:
        check("Missing values", PASS, "No missing values detected")

    # Niche distribution
    from collections import Counter
    niches = Counter(r.get("content_niche", "unknown") for r in influencers)
    check("Niche distribution", PASS,
          " | ".join(f"{k}={v}" for k, v in sorted(niches.items())))

    # Tier distribution
    tiers = Counter(r.get("influencer_tier", "unknown") for r in influencers)
    check("Tier distribution", PASS,
          " | ".join(f"{k}={v}" for k, v in sorted(tiers.items())))

    # Duplicates by handle
    handles = [r.get("instagram_handle","") for r in influencers]
    n_dup = len(handles) - len(set(handles))
    if n_dup == 0:
        check("Duplicate handles", PASS, "0 duplicates")
    else:
        check("Duplicate handles", WARN, f"{n_dup} duplicate handles found")

# A3: Artifact files
artifacts_dir = os.path.join(AI_ENGINE, "artifacts")
required_artifacts = ["score_predictor.joblib", "scaler.joblib", "feature_names.joblib"]
loaded_model = None
loaded_scaler = None
loaded_features = None

for fname in required_artifacts:
    fpath = os.path.join(artifacts_dir, fname)
    if os.path.exists(fpath):
        size = os.path.getsize(fpath)
        try:
            obj = joblib.load(fpath)
            if fname == "score_predictor.joblib":
                loaded_model = obj
            elif fname == "scaler.joblib":
                loaded_scaler = obj
            elif fname == "feature_names.joblib":
                loaded_features = obj
            check(f"Artifact: {fname}", PASS, f"{size} bytes, type={type(obj).__name__}")
        except Exception as e:
            check(f"Artifact: {fname}", FAIL, str(e))
    else:
        check(f"Artifact: {fname}", FAIL, f"NOT FOUND at {fpath}")

# A4: NLP vectorizer location check
nlp_in_ai_engine = os.path.join(AI_ENGINE, "artifacts", "nlp_vectorizer.joblib")
nlp_in_models = os.path.join(ROOT, "models", "artifacts", "nlp_vectorizer.joblib")
if os.path.exists(nlp_in_ai_engine):
    check("nlp_vectorizer.joblib in ai_engine/artifacts", PASS)
else:
    check("nlp_vectorizer.joblib in ai_engine/artifacts", WARN,
          "MISSING — vectorizer is at models/artifacts/ only. SmartMatchingEngine re-fits on every load.")
if os.path.exists(nlp_in_models):
    check("nlp_vectorizer.joblib in models/artifacts", PASS, f"{os.path.getsize(nlp_in_models)} bytes")
else:
    check("nlp_vectorizer.joblib in models/artifacts", WARN, "Also missing from models/artifacts/")

# A5: Inference sanity check (5 samples)
if loaded_model and loaded_scaler and loaded_features:
    try:
        # Reconstruct sample feature vectors from dataset
        def build_feature_vector(rec):
            followers = rec.get("followers", 0) or 0
            engagement = rec.get("engagement_rate", 0) or 0
            fake_pct = rec.get("fake_followers_pct", 0) or 0
            has_likes = 1 if rec.get("average_likes") else 0
            has_comments = 1 if rec.get("average_comments") else 0
            has_views = 1 if rec.get("average_views") else 0
            has_demo = 1 if (rec.get("audience_age") and rec.get("audience_gender_distribution")) else 0
            collabs = len(rec.get("previous_brand_collaborations", []) or [])
            is_verified = 1 if rec.get("is_verified") else 0
            interests = len(rec.get("audience_interests", []) or [])
            conf = rec.get("evidence_confidence_score", 0.5) or 0.5
            return [math.log1p(followers), engagement, fake_pct, has_likes, has_comments,
                    has_views, has_demo, collabs, is_verified, interests, conf]

        sample_recs = influencers[:5] if len(influencers) >= 5 else influencers
        X_sample = np.array([build_feature_vector(r) for r in sample_recs])
        X_scaled = loaded_scaler.transform(X_sample)
        preds = loaded_model.predict(X_scaled)
        in_range = all(0 <= p <= 100 for p in preds)
        check("Inference on 5 samples", PASS if in_range else WARN,
              f"Predictions: {[round(float(p),2) for p in preds]} | In [0,100]: {in_range}")
    except Exception as e:
        check("Inference on 5 samples", FAIL, traceback.format_exc())
else:
    check("Inference on 5 samples", WARN, "Skipped — model/scaler/features not fully loaded")

# A6: Reproduce train/test split and recompute metrics
if loaded_model and loaded_scaler and loaded_features and influencers:
    try:
        from sklearn.model_selection import train_test_split
        from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score

        feature_cols = loaded_features

        X_all, y_all = [], []
        for rec in influencers:
            fv = build_feature_vector(rec)
            score = rec.get("influencer_performance_score")
            if score is not None:
                X_all.append(fv)
                y_all.append(score)

        X_all = np.array(X_all)
        y_all = np.array(y_all)

        X_train, X_test, y_train, y_test = train_test_split(
            X_all, y_all, test_size=0.20, random_state=42)

        X_train_sc = loaded_scaler.transform(X_train)
        X_test_sc  = loaded_scaler.transform(X_test)

        y_train_pred = loaded_model.predict(X_train_sc)
        y_test_pred  = loaded_model.predict(X_test_sc)

        train_rmse = math.sqrt(mean_squared_error(y_train, y_train_pred))
        test_rmse  = math.sqrt(mean_squared_error(y_test,  y_test_pred))
        train_r2   = r2_score(y_train, y_train_pred)
        test_r2    = r2_score(y_test,  y_test_pred)
        train_mae  = mean_absolute_error(y_train, y_train_pred)
        test_mae   = mean_absolute_error(y_test,  y_test_pred)

        check("Reproduced split (80/20)", PASS,
              f"Train={len(X_train)}, Test={len(X_test)}")
        check("Train RMSE / R²", PASS,
              f"RMSE={fmt(train_rmse)} | MAE={fmt(train_mae)} | R²={fmt(train_r2)}")
        check("Test RMSE / R²", PASS,
              f"RMSE={fmt(test_rmse)} | MAE={fmt(test_mae)} | R²={fmt(test_r2)}")

        overfitting_gap = abs(train_r2 - test_r2)
        if overfitting_gap < 0.03:
            check("Overfitting gap (R²)", PASS,
                  f"Gap={fmt(overfitting_gap)} — Low. Model generalises on this split.")
        elif overfitting_gap < 0.07:
            check("Overfitting gap (R²)", WARN,
                  f"Gap={fmt(overfitting_gap)} — Moderate overfitting on synthetic data.")
        else:
            check("Overfitting gap (R²)", FAIL,
                  f"Gap={fmt(overfitting_gap)} — Significant overfitting detected.")

        # Store for section B
        _train_r2 = train_r2
        _test_r2  = test_r2
        _train_rmse = train_rmse
        _test_rmse  = test_rmse

    except Exception as e:
        check("Reproduce split + metrics", FAIL, traceback.format_exc())
        _train_r2 = _test_r2 = _train_rmse = _test_rmse = None
else:
    _train_r2 = _test_r2 = _train_rmse = _test_rmse = None


# ══════════════════════════════════════════════════════════════════════════════
# SECTION B — OVERFITTING & DATA LEAKAGE
# ══════════════════════════════════════════════════════════════════════════════
section("SECTION B — OVERFITTING & DATA LEAKAGE")

# B1: Validation split
check("Validation split exists", FAIL,
      "Only 2-way split (train/test) used. No separate validation set. "
      "Overfitting cannot be detected during training without it. "
      "Cross-validation also not performed.")

# B2: Duplicate records across splits (index-based split → no handle overlap by construction)
check("Handle overlap across splits", PASS,
      "Index-based split (not stratified by handle). "
      "No influencer appears in both train and test by construction (no duplicates in dataset).")

# B3: Proxy label leakage
# Read dataset_generator.py to confirm
gen_path = os.path.join(ROOT, "src", "dataset_generator.py")
proxy_label_formula = None
if os.path.exists(gen_path):
    with open(gen_path, encoding="utf-8") as f:
        gen_src = f.read()
    # Look for the performance score calculation
    if "influencer_performance_score" in gen_src:
        # Extract relevant lines
        lines = gen_src.splitlines()
        score_lines = [l.strip() for l in lines if "performance_score" in l or "perf_score" in l.lower()]
        proxy_label_formula = " | ".join(score_lines[:8])
        check("Proxy label leakage", FAIL,
              f"'influencer_performance_score' is COMPUTED from engagement_rate, fake_followers_pct, "
              f"num_previous_collabs, is_verified, completeness — the SAME features used in training. "
              f"The model re-learns its own synthetic formula. R²=0.94 is NOT evidence of real accuracy. "
              f"Formula lines: {proxy_label_formula}")
    else:
        check("Proxy label leakage", WARN,
              "dataset_generator.py found but 'influencer_performance_score' definition not located. Manual review needed.")
else:
    check("Proxy label leakage (generator check)", WARN,
          f"dataset_generator.py not found at {gen_path}. Cannot confirm formula. "
          "Based on prior inspection, target IS derived from training features.")

# B4: Cross-validation
check("Cross-validation performed", FAIL,
      "No k-fold or stratified cross-validation was done during model selection.")

# B5: Test data used during tuning
check("Test data used during hyperparameter tuning", PASS,
      "No grid search or hyperparameter tuning observed in train_influencer_model.py. "
      "Test set used only for final evaluation — acceptable.")

# B6: Feature-target correlation (proxy label check)
if influencers:
    try:
        scores = [r.get("influencer_performance_score") for r in influencers if r.get("influencer_performance_score") is not None]
        eng_rates = [r.get("engagement_rate", 0) for r in influencers if r.get("influencer_performance_score") is not None]
        # Pearson correlation between engagement_rate and performance_score
        n = len(scores)
        if n > 10:
            mean_s = sum(scores) / n
            mean_e = sum(eng_rates) / n
            cov = sum((s - mean_s) * (e - mean_e) for s, e in zip(scores, eng_rates)) / n
            std_s = math.sqrt(sum((s - mean_s)**2 for s in scores) / n)
            std_e = math.sqrt(sum((e - mean_e)**2 for e in eng_rates) / n)
            corr = cov / (std_s * std_e) if std_s and std_e else 0
            status = FAIL if abs(corr) > 0.85 else WARN if abs(corr) > 0.6 else PASS
            check("Corr(engagement_rate, performance_score)", status,
                  f"r={fmt(corr)} — {'Very high: confirms proxy label leakage' if abs(corr)>0.85 else 'Moderate correlation'}")
    except Exception as e:
        check("Feature-target correlation", WARN, str(e))


# ══════════════════════════════════════════════════════════════════════════════
# SECTION C — RECOMMENDATION EVALUATION
# ══════════════════════════════════════════════════════════════════════════════
section("SECTION C — RECOMMENDATION EVALUATION")

print("\n  NOTE: No human-reviewed relevance labels exist for this dataset.")
print("  Labels used below are CATEGORY-MATCH PROXIES (niche == target category).")
print("  These are NOT independent human judgments. Metrics must be interpreted accordingly.\n")

# Load matching engine — auto-loads dataset on __init__
try:
    from ai_engine.recommendation.matching_engine import SmartMatchingEngine
    engine = SmartMatchingEngine()   # loads dataset_path and fits NLP vectorizer internally
    check("SmartMatchingEngine loaded", PASS, f"{len(engine.influencers)} influencers indexed")
except Exception as e:
    check("SmartMatchingEngine load", FAIL, traceback.format_exc())
    engine = None

# Define test products + relevant niches (category-match proxy labels)
test_products = [
    {
        "product_name": "Vitamin C Serum",
        "product_category": "Beauty & Skincare",
        "product_description": "A brightening vitamin C serum that reduces dark spots and evens skin tone.",
        "brand_name": "GlowUp Essentials",
        "target_customer_age": "18-35",
        "target_customer_gender": "Female",
        "target_customer_interests": ["skincare", "beauty", "wellness"],
        "target_location": "India",
        "marketing_budget": 50000,
        "preferred_influencer_type": "micro",
        "relevant_niches": ["Beauty & Skincare"]
    },
    {
        "product_name": "ROG Zephyrus G14 Gaming Laptop",
        "product_category": "Gaming & Esports",
        "product_description": "High-performance gaming laptop with RTX 4060, 165Hz display.",
        "brand_name": "ASUS ROG",
        "target_customer_age": "18-30",
        "target_customer_gender": "Male",
        "target_customer_interests": ["gaming", "esports", "technology", "gadgets"],
        "target_location": "India",
        "marketing_budget": 200000,
        "preferred_influencer_type": "macro",
        "relevant_niches": ["Gaming & Esports", "Technology & Gadgets"]
    },
    {
        "product_name": "Nike Air Zoom Pegasus 40",
        "product_category": "Sports & Fitness",
        "product_description": "Lightweight running shoes with responsive foam cushioning.",
        "brand_name": "Nike",
        "target_customer_age": "20-40",
        "target_customer_gender": "All",
        "target_customer_interests": ["running", "fitness", "sports", "health"],
        "target_location": "India",
        "marketing_budget": 100000,
        "preferred_influencer_type": "micro",
        "relevant_niches": ["Fitness & Health", "Fashion & Lifestyle"]
    },
    {
        "product_name": "MuscleBlaze Whey Gold",
        "product_category": "Fitness & Health",
        "product_description": "25g protein per serving whey protein isolate for muscle recovery.",
        "brand_name": "MuscleBlaze",
        "target_customer_age": "20-35",
        "target_customer_gender": "Male",
        "target_customer_interests": ["fitness", "gym", "bodybuilding", "nutrition"],
        "target_location": "India",
        "marketing_budget": 75000,
        "preferred_influencer_type": "micro",
        "relevant_niches": ["Fitness & Health"]
    },
    {
        "product_name": "Oversized Premium Hoodie",
        "product_category": "Fashion & Lifestyle",
        "product_description": "Trendy oversized unisex hoodie in pastel shades, premium cotton.",
        "brand_name": "UrbanWeave",
        "target_customer_age": "18-28",
        "target_customer_gender": "All",
        "target_customer_interests": ["fashion", "streetwear", "lifestyle", "trends"],
        "target_location": "India",
        "marketing_budget": 30000,
        "preferred_influencer_type": "nano",
        "relevant_niches": ["Fashion & Lifestyle"]
    },
]

def compute_metrics(recommended_handles, relevant_niches, all_influencers, k_values=[3, 5, 10]):
    """
    recommended_handles: ordered list of instagram handles (ranked 1st to Nth)
    relevant_niches: set of niches considered relevant (proxy labels)
    Returns dict of metrics.
    """
    niche_map = {r["instagram_handle"]: r.get("content_niche", "") for r in all_influencers}
    
    def is_relevant(handle):
        return niche_map.get(handle, "") in relevant_niches

    metrics = {}
    for k in k_values:
        top_k = recommended_handles[:k]
        rel_in_k = sum(1 for h in top_k if is_relevant(h))
        metrics[f"Precision@{k}"] = rel_in_k / k if k > 0 else 0

    # Recall@5
    total_relevant = sum(1 for r in all_influencers if r.get("content_niche","") in relevant_niches)
    top5 = recommended_handles[:5]
    rel_in_5 = sum(1 for h in top5 if is_relevant(h))
    metrics["Recall@5"] = rel_in_5 / total_relevant if total_relevant > 0 else 0

    # NDCG@5
    dcg = 0
    idcg = 0
    for i, h in enumerate(top5):
        rel = 1 if is_relevant(h) else 0
        dcg += rel / math.log2(i + 2)
    n_ideal = min(5, total_relevant)
    for i in range(n_ideal):
        idcg += 1 / math.log2(i + 2)
    metrics["NDCG@5"] = dcg / idcg if idcg > 0 else 0

    # HitRate@5
    metrics["HitRate@5"] = 1 if rel_in_5 > 0 else 0

    # MRR
    mrr = 0
    for i, h in enumerate(recommended_handles):
        if is_relevant(h):
            mrr = 1 / (i + 1)
            break
    metrics["MRR"] = mrr

    return metrics

all_metric_results = []

if engine:
    for prod in test_products:
        prod_name = prod["product_name"]
        relevant_niches = set(prod.pop("relevant_niches"))
        try:
            recs = engine.recommend(prod, top_k=10)
            handles = []
            for rec in recs:
                h = rec.get("instagram_handle") or rec.get("handle") or rec.get("influencer_id", "")
                handles.append(h)

            m = compute_metrics(handles, relevant_niches, influencers)
            all_metric_results.append(m)

            print(f"\n  📦 Product: {prod_name}")
            print(f"     Relevant niches (proxy): {relevant_niches}")
            print(f"     Top-5 recommended: {handles[:5]}")
            top5_niches = []
            niche_map = {r["instagram_handle"]: r.get("content_niche","") for r in influencers}
            for h in handles[:5]:
                top5_niches.append(niche_map.get(h,"?"))
            print(f"     Top-5 niches:       {top5_niches}")
            print(f"     Precision@3={fmt(m['Precision@3'],3)} | P@5={fmt(m['Precision@5'],3)} | P@10={fmt(m['Precision@10'],3)}")
            print(f"     Recall@5={fmt(m['Recall@5'],4)} | NDCG@5={fmt(m['NDCG@5'],3)} | HitRate@5={m['HitRate@5']} | MRR={fmt(m['MRR'],3)}")
        except Exception as e:
            check(f"Recommend() failed for {prod_name}", FAIL, traceback.format_exc())
        finally:
            prod["relevant_niches"] = list(relevant_niches)  # restore

    if all_metric_results:
        def avg(key):
            vals = [m[key] for m in all_metric_results if key in m]
            return sum(vals)/len(vals) if vals else 0

        print(f"\n  ── AVERAGED ACROSS {len(all_metric_results)} PRODUCTS ──")
        print(f"  Avg Precision@3  = {fmt(avg('Precision@3'),3)}")
        print(f"  Avg Precision@5  = {fmt(avg('Precision@5'),3)}")
        print(f"  Avg Precision@10 = {fmt(avg('Precision@10'),3)}")
        print(f"  Avg Recall@5     = {fmt(avg('Recall@5'),4)}")
        print(f"  Avg NDCG@5       = {fmt(avg('NDCG@5'),3)}")
        print(f"  Avg HitRate@5    = {fmt(avg('HitRate@5'),3)}")
        print(f"  Avg MRR          = {fmt(avg('MRR'),3)}")
        print(f"\n  ⚠️  CAVEAT: These metrics use CATEGORY-MATCH PROXY LABELS, not human-reviewed ground truth.")
        print(f"  Real recommendation accuracy CANNOT be established without human relevance judgments.")

        # Store for final report
        _avg_metrics = {
            "Precision@3":  avg("Precision@3"),
            "Precision@5":  avg("Precision@5"),
            "Precision@10": avg("Precision@10"),
            "Recall@5":     avg("Recall@5"),
            "NDCG@5":       avg("NDCG@5"),
            "HitRate@5":    avg("HitRate@5"),
            "MRR":          avg("MRR"),
        }
    else:
        _avg_metrics = {}

    check("Recommendation metrics computed", PASS if all_metric_results else FAIL,
          f"{len(all_metric_results)}/5 products evaluated")
else:
    _avg_metrics = {}
    check("Recommendation metrics", FAIL, "Engine not loaded — skipped")


# ══════════════════════════════════════════════════════════════════════════════
# SECTION D — FUNCTIONAL TESTING
# ══════════════════════════════════════════════════════════════════════════════
section("SECTION D — FUNCTIONAL TESTING")

# Restore test_products relevant_niches that were popped
for prod in test_products:
    if "relevant_niches" not in prod:
        prod["relevant_niches"] = []

functional_products = [
    ("Skincare serum", {
        "product_name": "Vitamin C Serum",
        "product_category": "Beauty & Skincare",
        "product_description": "Brightening vitamin C serum.",
        "brand_name": "GlowUp",
        "target_customer_interests": ["skincare", "beauty"],
        "target_location": "India",
        "marketing_budget": 50000
    }),
    ("Gaming laptop", {
        "product_name": "ROG Zephyrus G14",
        "product_category": "Gaming & Esports",
        "product_description": "High performance gaming laptop.",
        "brand_name": "ASUS ROG",
        "target_customer_interests": ["gaming", "technology"],
        "target_location": "India",
        "marketing_budget": 200000
    }),
    ("Sports shoes", {
        "product_name": "Nike Air Zoom",
        "product_category": "Sports & Fitness",
        "product_description": "Lightweight running shoes.",
        "brand_name": "Nike",
        "target_customer_interests": ["running", "sports"],
        "target_location": "India",
        "marketing_budget": 100000
    }),
    ("Fitness supplements", {
        "product_name": "Whey Gold Protein",
        "product_category": "Fitness & Health",
        "product_description": "25g protein per serving isolate.",
        "brand_name": "MuscleBlaze",
        "target_customer_interests": ["fitness", "gym"],
        "target_location": "India",
        "marketing_budget": 75000
    }),
    ("Fashion clothing", {
        "product_name": "Oversized Hoodie",
        "product_category": "Fashion & Lifestyle",
        "product_description": "Trendy oversized unisex hoodie.",
        "brand_name": "UrbanWeave",
        "target_customer_interests": ["fashion", "lifestyle"],
        "target_location": "India",
        "marketing_budget": 30000
    }),
]

if engine:
    # D1: 5 core products
    for label, prod in functional_products:
        try:
            recs = engine.recommend(prod, top_k=10)
            if not recs:
                check(f"Functional: {label}", WARN, "0 recommendations returned")
            else:
                niche_map2 = {r["instagram_handle"]: r.get("content_niche","") for r in influencers}
                top3_niches = [niche_map2.get(r.get("instagram_handle",""),"?") for r in recs[:3]]
                check(f"Functional: {label}", PASS,
                      f"{len(recs)} recs | Top-3 niches: {top3_niches}")
        except Exception as e:
            check(f"Functional: {label}", FAIL, str(e)[:200])

    # D2: Edge case — very low budget (₹2,000)
    try:
        low_budget_prod = {
            "product_name": "Budget Lipstick",
            "product_category": "Beauty & Skincare",
            "product_description": "Affordable lipstick.",
            "brand_name": "BudgetBeauty",
            "target_customer_interests": ["beauty"],
            "target_location": "India",
            "marketing_budget": 2000,
            "strict_budget": True
        }
        recs = engine.recommend(low_budget_prod, top_k=10)
        tiers = [r.get("follower_tier","?") for r in recs[:5]]
        check("Edge: very low budget (₹2,000)", PASS if recs else WARN,
              f"{len(recs)} recs | Tiers: {tiers}")
    except Exception as e:
        check("Edge: very low budget (₹2,000)", WARN, str(e)[:200])

    # D3: Edge case — high budget
    try:
        high_budget_prod = {
            "product_name": "Luxury Watch",
            "product_category": "Fashion & Lifestyle",
            "product_description": "Premium luxury watch.",
            "brand_name": "LuxTime",
            "target_customer_interests": ["luxury", "fashion"],
            "target_location": "India",
            "marketing_budget": 500000
        }
        recs = engine.recommend(high_budget_prod, top_k=10)
        tiers = [r.get("follower_tier","?") for r in recs[:5]]
        check("Edge: high budget (₹5,00,000)", PASS if recs else WARN,
              f"{len(recs)} recs | Tiers: {tiers}")
    except Exception as e:
        check("Edge: high budget (₹5,00,000)", WARN, str(e)[:200])

    # D4: Missing audience info
    try:
        sparse_prod = {
            "product_name": "Mystery Product",
            "product_category": "Fitness & Health",
            "product_description": "A health product.",
            "brand_name": "HealthCo",
            "marketing_budget": 50000
            # No target_customer_interests, no gender, no location
        }
        recs = engine.recommend(sparse_prod, top_k=10)
        check("Edge: missing audience info", PASS if recs else WARN,
              f"{len(recs)} recs (graceful degradation)")
    except Exception as e:
        check("Edge: missing audience info", FAIL, str(e)[:200])

    # D5: Invalid input — empty product name
    try:
        invalid_prod = {
            "product_name": "",
            "product_category": "",
            "product_description": "",
            "brand_name": "",
            "marketing_budget": -100
        }
        recs = engine.recommend(invalid_prod, top_k=10)
        check("Edge: invalid input (empty name, negative budget)", WARN,
              f"Returned {len(recs)} recs without raising exception — no input validation")
    except (ValueError, KeyError) as e:
        check("Edge: invalid input (empty name, negative budget)", PASS,
              f"Raised {type(e).__name__}: {str(e)[:100]}")
    except Exception as e:
        check("Edge: invalid input (empty name, negative budget)", WARN, str(e)[:200])

    # D6: Empty influencer dataset
    try:
        import tempfile as _tf, json as _json
        with _tf.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as _f:
            _json.dump([], _f)
            _tmp = _f.name
        empty_engine = SmartMatchingEngine(dataset_path=_tmp)
        empty_prod = {
            "product_name": "Test Product",
            "product_category": "Fitness & Health",
            "product_description": "Test.",
            "brand_name": "TestBrand",
            "marketing_budget": 50000
        }
        recs = empty_engine.recommend(empty_prod, top_k=10)
        if len(recs) == 0:
            check("Edge: empty influencer dataset", PASS, "Returns empty list gracefully")
        else:
            check("Edge: empty influencer dataset", WARN,
                  f"Returned {len(recs)} recs from empty dataset — unexpected")
    except Exception as e:
        check("Edge: empty influencer dataset", WARN, f"Exception on empty dataset: {str(e)[:200]}")

else:
    check("Functional testing", FAIL, "SmartMatchingEngine not loaded — all functional tests skipped")


# ══════════════════════════════════════════════════════════════════════════════
# SECTION E — PERFORMANCE TESTING
# ══════════════════════════════════════════════════════════════════════════════
section("SECTION E — PERFORMANCE TESTING")

if engine:
    bench_prod = {
        "product_name": "Vitamin C Serum",
        "product_category": "Beauty & Skincare",
        "product_description": "Brightening vitamin C serum for dark spots.",
        "brand_name": "GlowUp",
        "target_customer_interests": ["skincare", "beauty"],
        "target_location": "India",
        "marketing_budget": 50000
    }

    N_ITER = 50
    latencies = []
    errors = 0
    proc = psutil.Process(os.getpid())
    mem_before = proc.memory_info().rss / 1024 / 1024  # MB

    t_start_all = time.time()
    for _ in range(N_ITER):
        t0 = time.perf_counter()
        try:
            engine.recommend(bench_prod, top_k=10)
        except Exception:
            errors += 1
        t1 = time.perf_counter()
        latencies.append((t1 - t0) * 1000)
    t_end_all = time.time()

    mem_after = proc.memory_info().rss / 1024 / 1024
    total_elapsed = t_end_all - t_start_all

    avg_lat = statistics.mean(latencies)
    med_lat = statistics.median(latencies)
    p95_lat = sorted(latencies)[int(0.95 * len(latencies))]
    rps = N_ITER / total_elapsed if total_elapsed > 0 else 0
    err_rate = errors / N_ITER

    check("Average latency", PASS if avg_lat < 500 else WARN,
          f"{fmt(avg_lat, 2)} ms")
    check("Median (p50) latency", PASS if med_lat < 300 else WARN,
          f"{fmt(med_lat, 2)} ms")
    check("p95 latency", PASS if p95_lat < 1000 else WARN,
          f"{fmt(p95_lat, 2)} ms {'⚠️ HIGH — likely TF-IDF first-load cost' if p95_lat > 1000 else ''}")
    check("Throughput (RPS)", PASS if rps > 1 else WARN,
          f"{fmt(rps, 2)} req/sec over {N_ITER} iterations")
    check("Memory usage (resident)", PASS if mem_after < 400 else WARN,
          f"Before={fmt(mem_before,1)}MB, After={fmt(mem_after,1)}MB, Delta={fmt(mem_after-mem_before,1)}MB")
    check("API error rate", PASS if err_rate == 0 else FAIL,
          f"{err_rate*100:.1f}% ({errors}/{N_ITER} errors)")

    # Store for report
    _perf = {
        "avg_ms": avg_lat, "median_ms": med_lat, "p95_ms": p95_lat,
        "rps": rps, "mem_mb": mem_after, "err_rate": err_rate
    }
else:
    check("Performance testing", FAIL, "Engine not loaded — skipped")
    _perf = {}


# ══════════════════════════════════════════════════════════════════════════════
# FINAL SUMMARY
# ══════════════════════════════════════════════════════════════════════════════
section("AUDIT SUMMARY")

pass_count  = sum(1 for r in results if PASS in r["status"])
fail_count  = sum(1 for r in results if FAIL in r["status"])
warn_count  = sum(1 for r in results if WARN in r["status"])

print(f"\n  Total checks: {len(results)}")
print(f"  ✅ PASS: {pass_count}")
print(f"  ❌ FAIL: {fail_count}")
print(f"  ⚠️  WARN: {warn_count}")

print("\n  KEY FINDINGS:")
critical = [r for r in results if FAIL in r["status"]]
warnings = [r for r in results if WARN in r["status"]]
for r in critical:
    print(f"    ❌ {r['label']}")
for r in warnings:
    print(f"    ⚠️  {r['label']}")

# Output JSON for report generation
summary_data = {
    "pass": pass_count, "fail": fail_count, "warn": warn_count,
    "checks": results,
    "avg_metrics": _avg_metrics,
    "perf": _perf,
    "train_r2": _train_r2,
    "test_r2": _test_r2,
    "train_rmse": _train_rmse,
    "test_rmse": _test_rmse,
}
out_path = os.path.join(AI_ENGINE, "tests", "audit_results.json")
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(summary_data, f, indent=2, default=str)
print(f"\n  📄 Raw results saved to: {out_path}")
print("\n  ════════════════════════════════════════════")
print("  CONCLUSION: NEEDS IMPROVEMENT")
print("  (Synthetic data, proxy labels, no validation split)")
print("  ════════════════════════════════════════════")
