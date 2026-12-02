# DealSense AI – Phase 5 Performance Testing Report

**Project Root:** `d:\dealsense`  
**Benchmark Script:** `ai_engine/evaluation/performance_testing.py`  
**Raw Results:** `ai_engine/evaluation/system_performance_report.json`  
**Dataset Pool:** `1,200` simulated influencer records (`unified_influencers.json`)

---

## 1. Executive Summary

| Metric | Measured Value |
| :--- | :--- |
| Engine Initialization (`1,200` records + TF-IDF fit) | `68.54 ms` |
| Recommendation Latency (Engine `recommend()`, 45 runs across 15 products) | **Avg `76.3 ms`** / p50 `70.59 ms` / p95 `113.54 ms` (min `48.15 ms`, max `164.44 ms`) |
| Recommendation Engine Throughput | **`13.1 req/sec`** (`0.0%` error rate) |
| `POST /recommend-influencers` ASGI API Latency (15 runs) | **Avg `81.97 ms`** / p50 `79.18 ms` / p95 `113.22 ms` |
| `POST /recommend-influencers` Throughput | **`12.2 req/sec`** |
| Mixed API Throughput (`60` requests across 4 endpoints) | **`46.64 req/sec`** (`0` API errors) |
| Process RSS Memory | Initial `198.36 MB` -> Loaded `205.22 MB` -> Final `209.53 MB` (**Delta `+4.31 MB`**) |
| Engine Error Handling (`_validate_product_profile`) | **`5 / 5`** invalid/missing input cases caught cleanly with `ValueError` |

*(Note: Eliminating the duplicate scoring/pre-autopsy pass inside `SmartMatchingEngine.recommend()` in Phase 2 substantially reduced recommendation latency from the earlier baseline of `444.8 ms` avg / `2.25 req/sec` down to `76.3 ms` avg / `13.1 req/sec`.)*

---

## 2. Recommendation Generation Across Varied Product Inputs

Tested `45` calls (`15` distinct synthetic products across all 10 influencer niches, alternating `strict_budget=False` and `strict_budget=True`, budgets ranging from `₹10,000` to `₹120,000`):

| Product ID | Category | Budget (INR) | Avg Latency (ms) | Returned Count |
| :--- | :--- | ---: | ---: | :---: |
| `eval_prod_01` | Technology & Gadgets | 45,000 | 89.57 | 10 |
| `eval_prod_02` | Beauty & Skincare | 25,000 | 78.61 | 10 |
| `eval_prod_03` | Fitness & Health | 40,000 | 68.59 | 10 |
| `eval_prod_04` | Fashion & Lifestyle | 30,000 | 70.41 | 10 |
| `eval_prod_05` | Food & Culinary | 18,000 | 69.88 | 10 |
| `eval_prod_06` | Travel & Adventure | 55,000 | 67.34 | 10 |
| `eval_prod_07` | Finance & Investing | 50,000 | 73.09 | 10 |
| `eval_prod_08` | Gaming & Esports | 75,000 | 78.51 | 10 |
| `eval_prod_09` | Parenting & Family | 22,000 | 66.19 | 10 |
| `eval_prod_10` | Home & Interior | 35,000 | 71.60 | 10 |
| `eval_prod_11` | Beauty & Skincare | 10,000 | 60.06 | 10 |
| `eval_prod_12` | Technology & Gadgets | 120,000 | 75.97 | 10 |
| `eval_prod_13` | Fitness & Health | 15,000 | 65.64 | 10 |
| `eval_prod_14` | Fashion & Lifestyle | 60,000 | 98.45 | 10 |
| `eval_prod_15` | Food & Culinary | 28,000 | 110.59 | 10 |

- Every scenario returned `10` ranked recommendations cleanly with `0` runtime exceptions.
- Low-budget strict scenario (`eval_prod_11`, `₹10,000`) completed fastest (`60.06 ms` avg) due to early strict-budget pruning.

---

## 3. FastAPI Endpoint Latency & Throughput (ASGI)

Measured over `15` iterations per endpoint (`60` total requests) using `httpx.ASGITransport(app=app)`:

| Endpoint | Avg (ms) | Median p50 (ms) | p95 (ms) | Min (ms) | Max (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `GET /health` | 1.39 | 0.98 | 6.91 | 0.80 | 6.91 |
| `POST /analyze-product` | 1.00 | 0.96 | 1.63 | 0.69 | 1.63 |
| `POST /analyze-influencer` | 1.40 | 1.36 | 2.09 | 1.05 | 2.09 |
| `POST /recommend-influencers` | 81.97 | 79.18 | 113.22 | 59.47 | 113.22 |

---

## 4. Memory Usage (`psutil` RSS)

- **Before engine load:** `198.36 MB`
- **After loading 1,200 records + fitting TF-IDF vectorizer:** `205.22 MB` (`+6.86 MB`)
- **After 45 engine recommendations + 60 API calls:** `209.53 MB` (`+4.31 MB` benchmark delta)
- Memory footprint remains compact (~`210 MB` total) with minimal growth under sustained repeated calls.

---

## 5. Error Handling Verification

- **Engine Input Validation (`5 / 5` passed):**
  - `non_dict_profile` -> `ValueError: Product profile must be a dictionary.`
  - `missing_product_name` -> `ValueError: Product profile must contain a non-empty string field 'product_name'.`
  - `empty_description` -> `ValueError: Product profile must contain a non-empty string field 'product_description'.`
  - `negative_budget` -> `ValueError: 'budget' must be a positive number.`
  - `invalid_tier` -> `ValueError: 'preferred_tier' must be one of: any, nano, micro, macro, mega.`
- **HTTP Endpoint Probes:**
  - Missing `product` payload -> `422`
  - Incomplete / invalid negative-budget payload missing required `brand_name` -> `422`
  - Unknown `influencer_id_a` on `/compare-influencers` -> `404`
  - *(Observation for future API hardening: `ai_engine/api/routes.py` does not currently wrap `engine.recommend()` `ValueError` in a `try/except ValueError -> HTTPException(400)` handler when a request passes Pydantic `ProductInput` schema validation yet has e.g. empty whitespace strings or `marketing_budget <= 0`.)*
