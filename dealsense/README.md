# DealSense AI – AI-Powered Influencer Recommendation Engine

DealSense AI is a product-first influencer marketing recommendation engine. Unlike traditional creator-first databases that require brands to manually filter through creators, DealSense AI turns the workflow around:

$$\text{PRODUCT SELLER} \longrightarrow \text{PRODUCT DETAILS} \longrightarrow \text{AI MATCHING ENGINE} \longrightarrow \text{BEST INFLUENCER RECOMMENDATIONS}$$

The platform incorporates two explainability and verification layers:
1. **Match Autopsy ("Why this creator?")**: Mathematical score decomposition, factor contribution breakdowns, and counterfactual "what-if" insights.
2. **Trust Radar ("Evidence before endorsement")**: Evidence completeness tracking, missing metric identification, and fake-follower/engagement anomaly flags, completely separated from product compatibility.

---

## 1. System Architecture

```
                    ┌──────────────────────────────────────────────┐
                    │            Product Seller Input              │
                    │ (Name, Category, Description, Target Age/    │
                    │  Gender, Interests, Location, Budget, Tier)  │
                    └──────────────────────┬───────────────────────┘
                                           │
                                    [ NLP Encoder ]
                              (Keywords, Embeddings, Niche)
                                           │
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              Hybrid Matching Engine                                    │
│  ├─ Product Niche Match (NLP Embeddings & Cosine Similarity)               [30%]       │
│  ├─ Audience Compatibility (Demographics, Interests, Target Overlap)       [25%]       │
│  ├─ Engagement Quality (Avg Engagement Rate, Fake Follower Discount)       [20%]       │
│  ├─ Budget Compatibility (Seller Budget vs. Estimated Rate)                [15%]       │
│  └─ Location Compatibility (Seller Target Location vs. Creator Base)       [10%]       │
└──────────────────────────────────────────┬─────────────────────────────────────────────┘
                                           │
                                           ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              Dual Explainability Layer                                 │
│  ├─ Match Autopsy: "Why this creator?" (Score breakdown, primary drivers, penalties)   │
│  └─ Trust Radar: "Evidence Before Endorsement" (Data freshness, missing fields score)  │
└──────────────────────────────────────────┬─────────────────────────────────────────────┘
                                           │
                                           ▼
                                [ Ranked Top-10 Output ]
```

---

## 2. Dataset Collection & Schema Alignment

### Dataset Sources

1. **Instagram Influencer Dataset (`sbkimcv` / ACM WWW '20):**
   - *Scale:* ~37 GB metadata, ~189 GB images across 33,935 creators and 9 core categories.
   - *License:* Research / academic citation required.
   - *Fields extracted:* Post captions, hashtags, user tags, timestamps, sponsorship labels, likes, comments.
2. **Dexfluence Indian Creator Index (`Shikha180224/dexfluence-indian-creator-index`):**
   - *Scale:* ~5,000 verified Indian creator records across Instagram and YouTube.
   - *License:* Creative Commons Attribution 4.0 (`CC-BY-4.0`).
   - *Fields extracted:* Handle, creator name, platform, niche, followers, avg engagement rate, location, verified status, fake followers %.
3. **Creator and Sponsor Dataset (`devmarketing/developer-creators-sponsors`):**
   - *Focus:* Developer and technology creators, sponsor relationships, brand campaign records.
   - *Fields extracted:* Creator handle, platform, sponsor brand, collaboration context, category.
4. **Unified Schema Dataset (`data/raw/influencer_training_data_backend_format.json`):**
   - Synthesized and schema-aligned backend format containing 1,200 multi-tier creator records (Nano, Micro, Macro, Mega) across 10 distinct Indian market niches.

### Missing Data Policy
Per project guidelines, missing real-world information is **never hallucinated**. Missing fields (such as private Instagram Graph API demographic metrics or unlisted rate cards) are assigned a conservative baseline and explicitly tracked in the **Trust Radar** panel with confidence penalties.

---

## 3. Weighted Recommendation Engine

Recommendations use a configurable weighted multi-factor scoring formula:

| Component | Default Weight | Description |
| :--- | :--- | :--- |
| **Product Niche Match** | **30%** | NLP TF-IDF cosine similarity comparing product title, category, description, and tags against creator content signatures. |
| **Audience Match** | **25%** | Demographic alignment (age bracket and gender distribution) plus target customer interest overlap. |
| **Engagement Quality** | **20%** | Actual engagement rate benchmarked against creator follower tier, penalized for fake followers (>10%) and comment anomalies. |
| **Budget Compatibility** | **15%** | Evaluation of seller marketing budget against creator collaboration rates. |
| **Location Compatibility**| **10%** | Pan-India or localized city/state geographic proximity matching. |

### Top 10 Output Format
For every candidate product, the engine outputs the top 10 ranked influencers containing:
- Influencer ID, Instagram handle, and verified profile URL
- Follower count and follower tier (`nano`, `micro`, `macro`, `mega`)
- Engagement rate and organic quality status
- Content niche and detailed audience information
- Match percentage (0% - 100%)
- Estimated collaboration cost (INR) with explicit basis of estimation
- Dynamic reason for recommendation (`why_recommended`)
- Strengths and possible limitations
- **Match Autopsy** (component scores, weighted contributions, primary drivers, penalties, and counterfactual "what-if" insight)
- **Trust Radar** (evidence confidence score, verification status, data freshness, missing fields checklist, and anomaly flags)

---

## 4. Model Training & Evaluation

The score predictor model evaluates overall influencer commercial performance and organic viability.

### Training Protocol & Anti-Data Leakage
- **Dataset:** 1,200 structured creator profiles.
- **Split:** 80% Train (960 records), 20% Test (240 records), partitioned with fixed random seed (`seed=42`).
- **Feature Scaling:** `StandardScaler` fitted **strictly on the training partition** and then transformed across the test set.

### Benchmark Results (Historical Synthetic Proxy-Target Run)

> **Governance Notice:** The metrics below reflect a historical development run trained on the synthetic heuristic label `influencer_performance_score` (proxy-target reconstruction, **not** real-world campaign accuracy). Supervised retraining is blocked in `train_influencer_model.py` and `src/trainer.py` until verified `REAL` campaign outcomes are collected.

| Model Architecture | RMSE ↓ | MAE ↓ | Synthetic Proxy R² |
| :--- | :--- | :--- | :--- |
| **Ridge Regression** (L2 Regularized Baseline) | 4.1289 | 3.3053 | 0.8985 |
| **Random Forest Regressor** (100 Trees, Depth 6) | 3.8898 | 3.0832 | 0.9099 |
| **Gradient Boosting Regressor** (120 Estimators, Depth 4) | **3.0968** | **2.4439** | **0.9429** |

**Legacy Baseline Artifact:** `GradientBoostingRegressor` (proxy reconstruction R² = 0.9429; awaiting real outcome labels before production ML evaluation).

### Saved Artifacts (`models/artifacts/`)
- `score_predictor.joblib`: Trained Gradient Boosting regression artifact.
- `scaler.joblib`: Fitted standard scaler.
- `feature_names.joblib`: Feature column schema.
- `nlp_vectorizer.joblib`: Fitted TF-IDF n-gram vectorizer.
- `brand_sponsorship_index.joblib`: Historical creator-brand co-occurrence lookup table.
- `models/evaluation_report.json`: Machine-readable evaluation report.

---

## 5. FastAPI Endpoints

### 1. `GET /health`
Returns service status, loaded creator count, model version, and active algorithms.

### 2. `POST /recommend-influencers`
Ranks and recommends the top influencers for a product.

**Request Payload:**
```json
{
  "product": {
    "product_name": "Noise Pulse 2 Smartwatch",
    "product_category": "Technology & Gadgets",
    "product_description": "Fitness tracking smartwatch with Bluetooth calling, 1.85-inch display, 100 sports modes, and 10-day battery life.",
    "brand_name": "Noise",
    "target_customer_age": "18-34",
    "target_customer_gender": "all",
    "target_customer_interests": ["smartwatch", "fitness", "wearables", "tech review"],
    "target_location": "India",
    "marketing_budget": 50000.0,
    "preferred_influencer_type": "micro"
  },
  "top_k": 10,
  "filter_budget": false
}
```

### 3. `POST /analyze-product`
Performs NLP keyword extraction and recommends optimal influencer tiers based on marketing budget and product positioning.

**Request Payload:**
```json
{
  "product_name": "Organic Vitamin C Radiance Serum",
  "product_category": "Beauty & Skincare",
  "product_description": "Brightening face serum with natural active ingredients and hyaluronic acid.",
  "brand_name": "Plum Goodness",
  "marketing_budget": 35000.0
}
```

### 4. `POST /analyze-influencer`
Analyzes a specific creator by ID or handle, evaluates engagement quality, predicts performance score, and generates the Trust Radar.

**Request Payload:**
```json
{
  "influencer_id": "inf_1001"
}
```

---

## 6. Setup and Execution Guide

### Prerequisites
- Python 3.10+ (Tested on Python 3.14)
- Virtual environment with dependencies

### Installation

```bash
# Clone or navigate to the repository
cd d:\dealsense

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows PowerShell:
.\venv\Scripts\Activate.ps1

# Install requirements
pip install -r requirements.txt
```

### Data Pipeline & Model Training

```bash
# 1. Generate schema-aligned raw dataset
python src/dataset_generator.py

# 2. Preprocess unified dataset and compute Trust Radar baselines
python src/preprocessing.py

# 3. Train predictive models and evaluate artifacts
python src/trainer.py
```

### Running the API Server

```bash
uvicorn src.app:app --host 0.0.0.0 --port 8000 --reload
```
Interactive Swagger API documentation will be accessible at: `http://localhost:8000/docs`

### Running the Test Suite

```bash
# Run engine unit tests
python tests/test_engine.py

# Run direct endpoint tests
python tests/test_endpoints_direct.py
```

---

## 7. Deliverables Summary

| Deliverable | Location |
| :--- | :--- |
| **Dataset Generation Script** | [src/dataset_generator.py](file:///d:/dealsense/src/dataset_generator.py) |
| **Preprocessing & Completeness** | [src/preprocessing.py](file:///d:/dealsense/src/preprocessing.py) |
| **NLP Matcher & TF-IDF Cosine Sim** | [src/nlp_matcher.py](file:///d:/dealsense/src/nlp_matcher.py) |
| **Engagement Quality Analyzer** | [src/engagement.py](file:///d:/dealsense/src/engagement.py) |
| **Audience & Demographic Matcher** | [src/audience.py](file:///d:/dealsense/src/audience.py) |
| **Match Autopsy ("Why this creator?")**| [src/autopsy.py](file:///d:/dealsense/src/autopsy.py) |
| **Trust Radar ("Evidence panel")** | [src/trust_radar.py](file:///d:/dealsense/src/trust_radar.py) |
| **Hybrid Recommendation Engine** | [src/engine.py](file:///d:/dealsense/src/engine.py) |
| **ML Model Trainer & Evaluator** | [src/trainer.py](file:///d:/dealsense/src/trainer.py) |
| **Saved Model Artifacts** | `models/artifacts/*.joblib` |
| **Evaluation Report** | [models/evaluation_report.json](file:///d:/dealsense/models/evaluation_report.json) |
| **FastAPI Application** | [src/app.py](file:///d:/dealsense/src/app.py) |
| **Comprehensive Test Suite** | `tests/test_engine.py`, `tests/test_endpoints_direct.py` |
| **Setup & Architecture Guide** | [README.md](file:///d:/dealsense/README.md) |
