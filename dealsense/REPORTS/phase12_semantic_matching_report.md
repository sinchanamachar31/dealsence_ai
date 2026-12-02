# DealSense AI – Phase 12 Extension: Semantic Matching & Complete Product NLP Report

**Completion Date:** 2026-12-01  
**Project Root:** `d:\dealsense`  
**Constraints Respected:** `1,200` `SYNTHETIC` creator records untouched, zero real Instagram APIs or scraping, no supervised models trained on proxy or AI-assisted labels, Phase 10 optimizations preserved, and full API response backward compatibility maintained.

---

## 1. Architecture & Implemented Changes

### Modified & Created Files
- **New:** `ai_engine/intelligence/semantic_encoder.py` — offline-first `SentenceTransformer` loader (`all-MiniLM-L6-v2`), creator/product full-sentence text builders, batch encoder (`batch_size=64`), SHA-256 fingerprint `.npz` cache, cosine similarity normalizer (`[0.0, 1.0]`), weight validator, and TF-IDF graceful fallback.
- **New:** `ai_engine/scripts/setup_semantic_model.py` — explicit one-time CLI setup script for downloading `sentence-transformers/all-MiniLM-L6-v2` into `ai_engine/artifacts/models/all-MiniLM-L6-v2` and precomputing `ai_engine/artifacts/influencer_embeddings_minilm.npz`.
- **Modified:** `ai_engine/recommendation/matching_engine.py` — hybrid matching (`60%` sentence embeddings + `40%` TF-IDF default, configurable `matching_mode` `"hybrid" | "tfidf" | "sentence"` & `semantic_weights`), empty-corpus TF-IDF safety guard, non-double-counted taxonomy & keyword integration (`bio_keywords` + `content_topics`), and budget-evidenced `tier_compatibility` scoring/explanations (`+3.0` exact, `+1.0`/`+1.5` adjacent, `+0.0` non-matching/unknown without excluding tiers).
- **Modified:** `ai_engine/api/routes.py` — wired full `analyze_product_requirements()` outputs (`product_description`, `primary_influencer_niche`, `related_niches`, `extracted_keywords`, `recommended_influencer_tier`, `target_demographics`, `campaign_objective`, `product_category`) into `/recommend-influencers` and `/compare-influencers`, exposed `product_nlp_summary`, and added optional `matching_mode` and `semantic_weights` fields on `RecommendationAPIRequest`.
- **Modified:** `src/schemas.py` & `ai_engine/preprocessing/product_preprocessing.py` — added optional `campaign_objective` / `campaign_goal` fields on `ProductInput` and fixed `CAMPAIGN_OBJECTIVES` normalization so canonical strings like `"Sales & Conversions"` are not silently overwritten as `"Brand Awareness"`. *(Backups saved as `src/schemas_pre_phase12_ext_backup.py` and `ai_engine/preprocessing/product_preprocessing_pre_phase12_ext_backup.py`.)*
- **Modified:** `ai_engine/recommendation/explainability.py` — extended `Match Autopsy` with `semantic_similarity`, `tfidf_similarity`, `matching_mode`, `tier_compatibility_note`, `campaign_goal`, and `matched_product_keywords`.
- **Tests Added / Updated:** `ai_engine/tests/test_phase12_semantic_matching.py` (new), `ai_engine/tests/test_phase12_fraud_and_quality.py`, `tests/test_phase12_api.py`.

---

## 2. Offline Model Setup, Embedding Generation & Caching Guide

### Dependencies & Local Environment Status
- **Verified Packages Already Installed (`D:\dealsense\venv`):** `sentence-transformers`, `torch`, `transformers`.
- **Runtime Offline Guarantee:** `load_local_sentence_transformer(..., allow_download=False)` passes `local_files_only=True` and prefers `ai_engine/artifacts/models/all-MiniLM-L6-v2` (or local HF cache). It **never** silently downloads from HuggingFace Hub during API execution. If neither the package nor local model files are available, `SmartMatchingEngine` logs a warning, sets `semantic_matcher.available = False`, and transparently falls back to `tfidf_fallback`.

### Explicit Installation & Offline Setup Instructions
```powershell
# 1. Install sentence-transformers if setting up a fresh environment
pip install sentence-transformers torch

# 2. Explicitly download all-MiniLM-L6-v2 locally and precompute 1,200 creator embeddings
python ai_engine/scripts/setup_semantic_model.py
```
This saves model weights (`model.safetensors`, ~`90.9 MB`) to `ai_engine/artifacts/models/all-MiniLM-L6-v2` and writes the `(1200, 384)` L2-normalized embedding cache to `ai_engine/artifacts/influencer_embeddings_minilm.npz`.

### Embedding Generation & Caching Design
1. **Influencer Corpus Batch Encoding (`fit_corpus`):**
   - `build_influencer_semantic_text()` builds coherent sentences from `content_niche`, `bio`, `bio_keywords`/`content_topics`, `audience_interests`, and `content_text`. Creators lacking any text are flagged `valid_mask[i] = False` and zero-vectored cleanly.
   - Non-empty texts are encoded in batches (`batch_size=64`, `float32`, L2-normalized).
   - SHA-256 fingerprint (`compute_corpus_fingerprint`) hashes `(model_basename, creator_count, influencer_id/handle, semantic_text)`. Any dataset text modification invalidates the `.npz` cache and triggers clean recomputation.
   - Disk cache persistence activates for catalogs `>= 100` records so small unit-test fixtures never overwrite production embeddings.
   - An in-process singleton model cache (`_MODEL_CACHE` + `_MODEL_LOCK`) ensures model weights load once per Python worker process.
2. **Request-Time Product Encoding:**
   - `build_product_semantic_text()` preserves complete product descriptions, brand/category context, audience interests, non-duplicate extracted keywords, and campaign goal as natural prose.
   - `encode_product_query()` encodes the incoming query vector once (`(384,)` L2-normalized), computes `embeddings @ query_vec`, clamps to `[0.0, 1.0]` with `nan_to_num`, and zeroes masked empty-description creators.

---

## 3. Experimental 3-Way Comparison: TF-IDF vs. Sentence Embedding vs. Hybrid

Evaluated across **20 diverse product descriptions** covering all **10 niches** (`15` canonical `evaluation_products.json` profiles + `5` paraphrase natural-sentence queries sharing minimal/zero keywords with target creator bios), plus `224` sequential latency calls per mode and exploratory scoring on `ai_assisted_relevance_labels.csv`.

### A. Similarity Scores, Ranking Shifts & Exploratory Relevance
| Metric | TF-IDF (`tfidf`) | Sentence (`sentence`, MiniLM) | Hybrid (`hybrid`, 60% Sem / 40% TF-IDF) |
| :--- | :---: | :---: | :---: |
| **Avg Top-10 `niche_score` (`20` queries)** | `39.70` | `51.32` | **`46.02`** |
| **Avg Top-10 `tfidf_similarity`** | `0.2462` | `0.2291` | `0.2362` |
| **Avg Top-10 `semantic_similarity`** | `N/A` | `0.3928` | `0.3866` |
| **Top-1 Winner Changed vs. TF-IDF (`20` queries)** | Baseline | — | **`8 / 20` (`40%`)** |
| **Top-5 / Top-10 Jaccard Overlap vs. TF-IDF** | `1.000 / 1.000` | `0.542 / 0.618` | `0.710 / 0.734` |
| **Exploratory `Precision@5` (`label >= 1`)**\* | `0.8800` | `0.8933` | **`0.9067` (`+2.67%` vs. TF-IDF)** |
| **Exploratory `Precision@10` (`label >= 1`)**\* | `0.7267` | `0.7467` | **`0.7467` (`+2.00%` vs. TF-IDF)** |
| **Exploratory `Recall@5` (`label >= 1`)**\* | `0.5278` | `0.5317` | **`0.5428` (`+1.50%` vs. TF-IDF)** |
| **Exploratory Graded `NDCG@5` / `NDCG@10`**\* | `0.9007 / 0.9073` | `0.8925 / 0.9027` | `0.9028 / 0.9050` |

\* *Governance Notice: Metrics above use exploratory AI-assisted relevance labels (`ai_assisted_relevance_labels.csv`), **not** independent human ground truth (`human_relevance_labels.csv` remains `0 / 300` blank). No human-grounded campaign accuracy is claimed.*

### B. Paraphrase & Explainability Behavior
- On paraphrased queries (e.g., `para_01`: *"Pocket-sized noise isolating wireless earphones built for daily train commuters"*, top candidate `inf_1507`), `tfidf_similarity = 0.2357` (`niche_score = 38.9`), whereas MiniLM captures topical equivalence (`semantic_similarity = 0.3254`, lifting hybrid `niche_score` to `43.2`).
- Every recommendation item exposes `tfidf_similarity`, `semantic_similarity`, `matching_mode`, `tier_compatibility` (`recommended_tier`, `creator_tier`, `status`, `bonus`, `explanation`), and updated `Match Autopsy` metadata cleanly alongside existing `reason`, `Trust Radar`, and `Match Autopsy` drivers.

### C. Missing-Data Handling
- Empty creator descriptions (`bio`, `content_text`, `content_niche`, `bio_keywords` all empty) are masked (`valid_mask=False`, `semantic_similarity=0.0`), empty TF-IDF corpora safely return zero similarity vectors without raising `ValueError: empty vocabulary`, and missing/unknown `follower_tier` entries receive `tier_guidance_bonus = 0.0` (`status="unknown_creator_tier"`) with an explanatory limitation rather than crashing or being silently dropped.

---

## 4. Performance, Initialization & Memory Benchmarks

### Cold vs. Warm Initialization & Process Memory (`phase12_semantic_benchmark.py`)
- **TF-IDF Only (`enable_semantic=False`):** Init `533.02 ms`, process RSS `163.27 -> 181.89 MB` (`+18.62 MB`).
- **Cold Semantic Load (`clear_model_cache()` + `.npz` reload):** Init `15,843.74 ms` (one-time PyTorch/Transformers + `all-MiniLM-L6-v2` weight load), process RSS `492.02 MB` (`+310.13 MB` PyTorch & model footprint).
- **Warm Semantic Init (Singleton model + `.npz` cache hit):** **`591.25 ms`** (isolated `phase10_bench.py`: **`436.47 ms`**; `+58 ms` over TF-IDF-only init).

### Phase 10 Workload Replay With Hybrid Semantic Matching (`phase10_bench.py semantic`)
- **`10`-Call `cProfile`:** `448,559` calls in **`0.252 s`** (`compute_similarities` across 10 calls = `0.004 s` cumulative; all Phase 10 two-pass caching and precompiled regex optimizations remain intact).
- **`224` Sequential `recommend()` Requests:** **`17.43 ms` avg** (`< 20 ms`), P50 `15.94 ms`, P95 `30.59 ms`, P99 `33.35 ms`, **`57.37 req/s`**, `0.0%` errors.
- *(Note: On an earlier 3-mode back-to-back comparison loop during background CPU load, sequential averages measured `33.50 ms` TF-IDF, `47.69 ms` sentence, and `47.09 ms` hybrid due to host CPU sharing + fresh sentence batch variability.)*
- **Concurrent ASGI Bursts (`POST /recommend-influencers`):**
  - `20 Concurrent`: avg `658.15 ms`, P95 `905.11 ms`, wall `913.53 ms`, **`21.89 req/s`**, `0` errors
  - `50 Concurrent`: avg `1,321.10 ms`, P95 `1,678.88 ms`, wall `1,715.43 ms`, **`29.15 req/s`**, `0` errors
  - `100 Concurrent`: avg `1,479.26 ms`, P95 `2,522.83 ms`, wall `2,608.26 ms`, **`38.34 req/s`**, `0` errors
- **Invalid Input Status Probes:** `[400, 400, 400, 422]` (`100%` preserved).
- **RSS Memory (`phase10_bench.py semantic`):** `488.52 MB` start -> `507.43 MB` loaded -> `624.66 MB` post-burst peak (`253.8%` CPU intra-op threads during concurrent bursts).

---

## 5. Automated Test Results (`68 / 68` Passing)

- **`ai_engine/tests`** (`D:\dealsense\venv\Scripts\python.exe -m unittest discover -v -s "d:\dealsense\ai_engine\tests"`):
  - **`46 / 46` passed in `35.315 s` (`OK`)** — covers `test_phase12_semantic_matching.py` (paraphrase matching, exact keywords, hybrid weights & validation, full NLP fields & tier compatibility, missing creator descriptions, offline missing model/package fallback, cache hit/invalidation, deterministic ranking), `test_phase12_fraud_and_quality.py`, `test_evaluation_metrics.py`, `test_phase9_dataset_integrity.py`, `test_phase7_reliability.py`, `test_phase2_improvements.py`, and `test_all_modules.py`.
- **Root `tests/`** (`D:\dealsense\venv\Scripts\python.exe -m unittest discover -v -s "d:\dealsense\tests"`, executed outside Windows sandbox due to `IsolatedAsyncioTestCase` pipe constraint):
  - **`22 / 22` passed in `1.089 s` (`OK`)** — verifies `POST /recommend-influencers` with `product_nlp_summary`, `matching_mode` switching, `semantic_weights` HTTP `400` validation, `tier_compatibility`, `POST /compare-influencers`, `POST /analyze-influencer`, and all prior endpoint contracts.

---

## 6. Known Limitations & Unresolved Notes

1. **Experimental `60 / 40` Weight Calibration Without Human Ground Truth:** While hybrid (`60/40`) outperformed TF-IDF and sentence-only on exploratory AI-assisted `Precision@5` (`0.9067` vs. `0.8800`), these weights remain experimental until `ai_engine/datasets/evaluation/human_relevance_labels.csv` (`0 / 300` currently filled) receives independent human annotation.
2. **Higher Memory Footprint (`+310 MB` RSS):** Loading PyTorch and `all-MiniLM-L6-v2` raises baseline process RSS from `~182 MB` to `~492–507 MB` (peaking at `624.66 MB` during `100`-concurrent bursts).
3. **Request-Time Transformer Latency vs. Pure TF-IDF:** Query encoding increases single-process concurrent `20–100` ASGI burst latency (`364–1,639 ms` TF-IDF -> `913–2,608 ms` hybrid); deployments under heavy concurrent load should run multiple worker processes (`uvicorn --workers N`) or optionally set `matching_mode="tfidf"` / `enable_semantic=False` for lower memory/latency SLAs.
4. **English-Centric Model (`all-MiniLM-L6-v2`) & Unconnected Legacy Artifacts:** `all-MiniLM-L6-v2` is English-oriented (multilingual creators using regional scripts would need a multilingual SentenceTransformer), and pre-existing `RankingEngine` / legacy `score_predictor.joblib` remain untouched outside the live matching pipeline.
