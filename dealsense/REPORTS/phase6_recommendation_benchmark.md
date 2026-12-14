# DealSense Phase 6 · Offline ranking benchmark

13 December 2026 · feature/ai-engine

**Keep production weights unchanged.** The default reach ranking narrowly leads category sorting on mean NDCG@10 (0.8164 versus 0.8141), yet wins on only six campaigns, ties on one and loses on eight. The evidence supports a follow-up experiment. No human ratings, clicks, conversions, actual reach or campaign outcomes were available.

## Data and interpretation

The seed-42 development dataset contains 1,200 synthetic profiles. The existing sampling script selects 8 same-niche, 5 related and 7 unrelated candidates per synthetic campaign before shuffling. The checked-in pools cover 15 campaigns, 20 profiles each, 300 pairs and 268 distinct creators. These results describe reranking inside those pools. Unjudged profiles outside each pool were excluded from all methods.

All 300 reviewer cells in the primary human template were blank. The alternate template and legacy backups also had no reviewer grades. The only completed source was ai_assisted_relevance_labels.csv with 166 zeroes, 103 ones and 31 twos. This is weak supervision. The rubric rewards niche, engagement and affordability, which overlap with the inputs to ranking. Agreement with these labels cannot establish real-world effectiveness. The dashboard separately uses a seeded exact-niche heuristic.

The offline adapter runs the backend rank_creators service with storage reads replaced by fixed records. It converts engagement percentages to fractions, uses dataset collaboration prices as recommended fees, and maps the actual synthetic profile fields. The dataset has no synced comments or demand points. The promotion-fit proxy uses only the bridge's capped engagement term with zero demand points. The semantic input uses the live mapping of niche and bio, with no fabricated comments. Strict filtering stays off so all methods see identical candidates.

## Matched comparison

| Method | P@5 | R@10 | NDCG@10 | MRR | Over budget @10 | Audience @10 |
|---|---:|---:|---:|---:|---:|---:|
| category | 0.8267 | 0.8455 | 0.8141 | 0.9167 | 30.00% | 59.78 |
| tfidf | 0.7867 | 0.8336 | 0.7970 | 0.9167 | 31.33% | 60.06 |
| minilm | 0.8133 | 0.8202 | 0.7684 | 0.8000 | 32.00% | 59.44 |
| hybrid | 0.8400 | 0.8202 | 0.7773 | 0.7889 | 32.00% | 59.44 |
| max_reach | 0.8533 | 0.7802 | 0.8164 | 0.8889 | 24.67% | 61.11 |
| min_cost_per_click | 0.8133 | 0.7694 | 0.7753 | 1.0000 | 2.00% | 56.30 |
| max_engagement | 0.5733 | 0.6112 | 0.6137 | 0.7778 | 16.00% | 55.35 |

The first four rows apply unchanged under every objective. Category uses the backend category overlap score. TF-IDF, MiniLM and hybrid sort by the corresponding normalized service diagnostics alone. Hybrid uses 60% MiniLM and 40% lexical similarity. The last three rows are the full five-factor service with audience and budget intelligence. Ties use ascending numeric creator ID.

Metrics are macro means over campaigns. Precision counts grades ≥1 in the first five divided by five. Recall divides relevant hits in the first ten by all relevant candidates in that pool. NDCG uses graded gain 2^grade − 1, log2(rank + 1) discount and the full pool's ideal top ten. MRR uses the first grade ≥1 anywhere in the pool. Over-budget rate counts top-ten fees strictly above the campaign budget, across 150 slots per method. Audience is the mean internal audience-fit score out of 100 in those slots. It is a descriptive diagnostic with circularity when the ranker uses audience fit.

The category-heavy design favors category sorting. Hybrid improves precision over TF-IDF but loses on mean NDCG and reciprocal rank. The cost preset admits 3 over-budget placements out of 150. Its MRR of 1 means every first result was at least partially relevant. This says nothing about actual cost per click.

## Sensitivity

The following runs transfer weight between audience and the whole creator-product compatibility factor. The suffix is the resulting compatibility weight. The other three factors stay fixed. The unmodified reference rows are above. All variants use the live scorer before rounding rather than replaying rounded table values.

| Method | P@5 | R@10 | NDCG@10 | MRR | Over budget @10 | Audience @10 |
|---|---:|---:|---:|---:|---:|---:|
| max_engagement/semantic_0.000 | 0.5733 | 0.6112 | 0.6206 | 0.7833 | 16.00% | 55.52 |
| max_engagement/semantic_0.110 | 0.5867 | 0.6112 | 0.6012 | 0.7444 | 16.00% | 55.35 |
| max_engagement/semantic_0.150 | 0.5867 | 0.6112 | 0.6085 | 0.7778 | 16.00% | 55.24 |
| max_reach/semantic_0.000 | 0.8400 | 0.7688 | 0.8111 | 0.8889 | 25.33% | 61.14 |
| max_reach/semantic_0.460 | 0.8533 | 0.8563 | 0.8723 | 0.9667 | 24.00% | 60.73 |
| max_reach/semantic_0.850 | 0.8400 | 0.8575 | 0.8709 | 0.9000 | 25.33% | 59.22 |
| min_cost_per_click/semantic_0.000 | 0.8133 | 0.7366 | 0.7420 | 0.9333 | 2.00% | 56.80 |
| min_cost_per_click/semantic_0.045 | 0.8267 | 0.7627 | 0.7760 | 1.0000 | 2.00% | 56.07 |
| min_cost_per_click/semantic_0.060 | 0.8400 | 0.7435 | 0.7637 | 0.9667 | 2.00% | 55.25 |

Under max reach, changing audience/compatibility from 78/7 to 39/46 increased NDCG by 0.0559, improved recall from 0.7802 to 0.8563 and held P@5 at 0.8533. Mean audience fit fell from 61.11 to 60.73. This won on 13 campaigns, tied on one and lost on one. Removing audience entirely did slightly worse on NDCG than the halfway transfer. The same transfer strategy did little for cost and hurt engagement NDCG. At the default 60/40 mix, MiniLM has a maximum direct contribution of 4.2 points for reach and engagement, and 1.8 for cost. Targeted audience scoring can also displace follower reach inside the reach preset. Measure actual reach before selecting a replacement.

### MiniLM share within the compatibility factor

| MiniLM / TF-IDF | Pure similarity NDCG | Reach NDCG | Cost NDCG | Engagement NDCG |
|---|---:|---:|---:|---:|
| 0/100 | 0.7970 | 0.5942 | 0.8121 | 0.7409 |
| 40/60 | 0.7773 | 0.5981 | 0.8164 | 0.7662 |
| 60/40 | 0.7773 | 0.6137 | 0.8164 | 0.7753 |
| 80/20 | 0.7772 | 0.6139 | 0.8188 | 0.7800 |
| 100/0 | 0.7684 | 0.6276 | 0.8222 | 0.7804 |

The 60/40 split did not dominate. For example, increasing MiniLM from 60% to 100% raised full reach NDCG by only 0.0058. The [aggregate JSON](../ai_engine/evaluation/phase6_results.json) contains all metrics, additional blends, file hashes, versions, weights and failure tuples (campaign, objective, first ID, first highest-grade ID, its rank, first fee, budget).

### Per-campaign NDCG@10

| Campaign | Category | Reach | Reach with 39/46 | Cost | Engagement |
|---|---:|---:|---:|---:|---:|
| eval_prod_01 | 0.8554 | 0.9063 | 0.9405 | 0.8353 | 0.7985 |
| eval_prod_02 | 0.6915 | 0.9416 | 0.9901 | 0.6418 | 0.5850 |
| eval_prod_03 | 0.9444 | 0.7882 | 0.8021 | 0.9595 | 0.5142 |
| eval_prod_04 | 0.8701 | 0.8701 | 0.8701 | 0.7910 | 0.5384 |
| eval_prod_05 | 0.8541 | 0.8706 | 0.9103 | 0.6621 | 0.4865 |
| eval_prod_06 | 0.7559 | 0.8732 | 0.9059 | 0.6887 | 0.6185 |
| eval_prod_07 | 0.9098 | 0.8589 | 0.9518 | 0.8458 | 0.8334 |
| eval_prod_08 | 0.7467 | 0.8926 | 0.9237 | 0.5942 | 0.5669 |
| eval_prod_09 | 0.6860 | 0.6504 | 0.7860 | 0.9285 | 0.7469 |
| eval_prod_10 | 0.9495 | 0.8805 | 0.9091 | 0.7277 | 0.6963 |
| eval_prod_11 | 0.7782 | 0.5899 | 0.6139 | 0.7746 | 0.4016 |
| eval_prod_12 | 0.9023 | 0.8791 | 0.9379 | 0.8267 | 0.7772 |
| eval_prod_13 | 0.8663 | 0.8407 | 0.8076 | 0.7820 | 0.5413 |
| eval_prod_14 | 0.6181 | 0.5599 | 0.8891 | 0.7608 | 0.3008 |
| eval_prod_15 | 0.7833 | 0.8442 | 0.8461 | 0.8111 | 0.7995 |

## Ranking failures

Nine of the 45 full-engine first results had grade zero, including three reach, six engagement and zero cost results. These are disagreements with the AI rubric.

- Campaign 11, sunscreen. Reach ranked inf_1625 first at ₹58,000 against ₹10,000. Its audience score of 80.71 outweighed the budget score of 10. Grade-two inf_1084 was sixth. The 39/46 variant still scored just 0.614 NDCG. Use strict filtering for hard caps.
- Campaign 03, whey protein. Engagement ranked inf_2056 first with historical performance 72.7 but product compatibility 0.63. Grade-two inf_1856 ranked third. A relevance floor merits testing before sorting by engagement.
- Campaign 13, resistance bands. The proposed reach transfer reduced NDCG from 0.841 to 0.808. Review losses as well as wins before generalizing.

## Performance and reproducibility

Measured in a fresh Python 3.13.12 process on Windows 11, CPU, two OpenMP threads, local MiniLM, scikit-learn 1.8.0. No HTTP, SQL, model download or concurrent load. Cold means the first 20-profile ranking after data and module imports, including lazy model loading, profile and query inference. The semantic stage includes live cache handling, encoding and blending. TF-IDF is outside that stage.

| Scope | First call | Cached median | Cached p95 |
|---|---:|---:|---:|
| Semantic stage | 5,883.04 ms | 0.274 ms | 0.414 ms |
| Whole ranking | 5,885.23 ms | 2.143 ms | 2.822 ms |

Cached measurements use five identical repeats per campaign (75 samples), with the same profiles and product. The p95 uses the 72nd ordered sample. A cache hit avoids new neural inference. All 450 service calls used hybrid mode, with 0 fallbacks. Explicit lexical baselines are intentional and excluded from fallback counting. The CLI fails closed if a semantic comparison cannot run. One cold observation cannot establish a startup SLA. Repeated runs reproduced the campaign rankings and metrics, while timings varied.

From the repository root with the backend and requirements-minilm.txt dependencies installed, run in PowerShell:

```powershell
$env:OMP_NUM_THREADS = "2"
python -B -m dealsense.ai_engine.evaluation.benchmark_ranking | Set-Content -Encoding utf8 phase6-run.json
```

The CLI emits the aggregate file plus a campaigns object containing every ranking, grade and factor breakdown. Compare results excluding latency and machine-specific metadata. Run the full Python suite from dealsense with the repository root and dealsense on PYTHONPATH and temporary SQLite URLs for both databases. Use scikit-learn 1.8.0 for the serialized legacy estimators. Run the frontend tests from frontend with react-scripts test --watchAll=false --runInBand.

## Validation and next decisions

The original 39-test run reproduced 173 warnings. Sixteen deprecated Pydantic Field example warnings were resolved by moving examples to JSON schema metadata. The remaining 156 datetime.utcnow warnings originate in SQLAlchemy column defaults and one BlockingPortal warning in the Starlette/AnyIO integration. No schema or dependency internals were changed. The full suite passed 115 Python tests with 157 warnings. All 10 React tests passed.

The 15 queries share some creators, the sample deliberately enriches niche matches, and tuning and scoring used the same small pools. No significance or generalization claim is warranted. Obtain blinded independent judgments for the existing pools and a separate held-out query set. Include objective-specific ratings and track actual delivered reach, clicks, spend and engagement with consent. Compare the reach transfer and a minimum compatibility rule on held-out campaigns. Benchmark larger candidate counts and concurrent requests before choosing cache or latency targets.
