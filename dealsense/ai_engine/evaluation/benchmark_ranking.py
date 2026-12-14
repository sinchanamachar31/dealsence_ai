"""Run from the repository root with python -m dealsense.ai_engine.evaluation.benchmark_ranking."""
import csv
import hashlib
import json
import os
import platform
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

if __name__ == "__main__":
    os.environ.update(SIM_DATABASE_URL="sqlite://", DEALSENSE_DATABASE_URL="sqlite://",
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      DEALSENSE_SENTENCE_MODEL="all-MiniLM-L6-v2")

from backend.services import matching as service
from dealsense.ai_engine.evaluation.evaluate_human_relevance import (
    precision_at_k, recall_at_k, ndcg_at_k,
)
from dealsense.ai_engine.intelligence.semantic_encoder import hybrid_similarity

DATA = Path(__file__).resolve().parents[1] / "datasets"
EVAL = DATA / "evaluation"
FILES = [DATA / "processed/unified_influencers.json", EVAL / "evaluation_products.json",
         EVAL / "human_relevance_labels.csv", EVAL / "ai_assisted_relevance_labels.csv"]
SEM = "creator_product_compatibility"


def metrics(order, labels):
    if len(order) != len(labels) or set(order) != set(labels):
        raise ValueError("Ranking must be a permutation of the judged pool")
    ranked = [labels[i] for i in order]
    pool = list(labels.values())
    return dict(p5=precision_at_k(ranked, 5), r10=recall_at_k(ranked, pool, 10),
                ndcg=ndcg_at_k(ranked, pool, 10),
                mrr=next((1/r for r, grade in enumerate(ranked, 1) if grade >= 1), 0.0))


def read_pools(path):
    pools = defaultdict(dict)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            grade = row["reviewer_label"].strip()
            if not grade:
                continue
            pool = pools[row["product_id"]]
            key = int(row["influencer_id"].removeprefix("inf_"))
            if key in pool or grade not in {"0", "1", "2"}:
                raise ValueError("Invalid or duplicate judgment")
            pool[key] = int(grade)
    return pools


def load():
    creators = json.loads(FILES[0].read_text(encoding="utf8"))
    records = {int(r["influencer_id"].removeprefix("inf_")): r for r in creators}
    products = {p["product_id"]: p for p in json.loads(FILES[1].read_text(encoding="utf8"))}
    human, ai = map(read_pools, FILES[2:])
    if human and any(set(human.get(q, {})) != set(ids) for q, ids in ai.items()):
        raise ValueError("Incomplete human judgments: evaluate separately, never mix with AI grades")
    pools = human or ai
    if set(products) != set(pools) or any(len(ids) < 10 or not ids.keys() <= records.keys()
                                          for ids in pools.values()):
        raise ValueError("Missing campaign, creator or insufficient judgments")
    return records, products, pools, "human" if human else "ai_assisted"


def candidates(records, ids):
    listings, creators = [], {}
    for i in sorted(ids):
        r = records[i]
        er = r["engagement_rate"] / 100
        creators[i] = SimpleNamespace(**r)
        listings.append(SimpleNamespace(
            sim_creator_id=i, creator_name=r["name"], creator_handle=r["instagram_handle"],
            niche=r["content_niche"], followers=r["followers"], engagement_rate=er,
            recommended_fee=r["estimated_collaboration_price"], updated_at=None,
            promotion_fit_score=round(min(er * 100, 20), 2),  # bridge with no demand points
        ))
    return listings, creators, {}


def rank(scores):
    return sorted(scores, key=lambda i: (-scores[i], i))


def shift(weights, delta):
    """Transfer weight from audience to compatibility, keeping the other factors fixed."""
    result = weights.copy()
    result["audience_relevance"] -= delta
    result[SEM] += delta
    if min(result.values()) < 0:
        raise ValueError("Invalid weight transfer")
    return result


def summary(values):
    return {key: round(mean(v[key] for v in values), 5) for key in values[0]}


def evaluate():
    records, products, pools, source = load()
    timings, details = [], {}
    semantic_ms = []
    score_profiles = service._compatibility_scores

    def timed_scores(*args):
        start = perf_counter()
        values = score_profiles(*args)
        semantic_ms.append((perf_counter() - start) * 1000)
        return values

    cached_semantic = []
    modes = Counter()
    groups = defaultdict(list)
    failures = []
    for q in sorted(products):
        p, labels = products[q], pools[q]
        pool = candidates(records, labels)
        args = dict(product_name=p["product_name"], category=p["product_category"],
                    description=p["product_description"], budget=p["marketing_budget"],
                    target_age_range=p.get("target_customer_age"), target_gender=p.get("target_customer_gender"),
                    target_interests=p.get("target_customer_interests"), target_location=p.get("target_location"),
                    top_k=len(labels), core_db=None, sim_db=None)
        # Replace only storage access in this isolated CLI process. No DB connections.
        with patch.object(service, "_compatibility_scores", timed_scores), patch.object(
                service, "_candidate_data", return_value=pool), patch.object(
                service, "_interest_categories", return_value={}):
            def run(obj, weights=None):
                start = perf_counter()
                response = service.rank_creators(**args, objective=obj, weights=weights)
                elapsed = (perf_counter() - start) * 1000
                modes[response["matching_mode"]] += 1
                if response["matching_mode"] != "hybrid" or response["model_name"] != "all-MiniLM-L6-v2":
                    raise RuntimeError(f"MiniLM comparison unavailable: {modes}")
                return response["results"], elapsed

            original, first = run("max_reach")
            if not timings:
                cold = first
            rows = {r["sim_creator_id"]: r for r in original}
            orders = {"category": rank({i: service._category_score(p["product_category"], r["niche"])
                                         for i, r in rows.items()})}
            for name, field in [("tfidf", "tfidf_similarity"), ("minilm", "semantic_similarity"),
                                ("hybrid", "compatibility_similarity")]:
                orders[name] = rank({i: r[field] for i, r in rows.items()})
            for ratio in (.2, .4, .5, .6, .8):
                weights = {"sentence_weight": ratio, "tfidf_weight": 1-ratio}
                orders[f"blend_{ratio}"] = rank({
                    i: float(hybrid_similarity(r["semantic_similarity"], r["tfidf_similarity"], weights))
                    for i, r in rows.items()})
            for obj, weights in service.OBJECTIVE_WEIGHTS.items():
                output, _ = run(obj)
                orders[obj] = [r["sim_creator_id"] for r in output]
                for delta in (-weights[SEM], weights["audience_relevance"]/2, weights["audience_relevance"]):
                    variant, _ = run(obj, shift(weights, delta))
                    orders[f"{obj}/semantic_{weights[SEM]+delta:.3f}"] = [
                        r["sim_creator_id"] for r in variant]
                for ratio in (0.0, 0.4, 0.8, 1.0):
                    blend = {"sentence_weight": ratio, "tfidf_weight": 1-ratio}
                    with patch.dict("dealsense.ai_engine.intelligence.semantic_encoder.DEFAULT_SEMANTIC_WEIGHTS",
                                    blend):
                        variant, _ = run(obj)
                    orders[f"{obj}/blend_{ratio}"] = [r["sim_creator_id"] for r in variant]
            for _ in range(5):
                repeat, elapsed = run("max_reach")
                if repeat != original:
                    raise ValueError("Non-deterministic ranking")
                timings.append(elapsed)
                cached_semantic.append(semantic_ms[-1])

        details[q] = {}
        for name, order in orders.items():
            top = [rows[i] for i in order[:10]]
            scores = metrics(order, labels)
            scores["over"] = mean(not r["budget_fit"]["within_budget"] for r in top)
            scores["audience"] = mean(r["audience_fit"]["score"] for r in top)
            groups[name].append(scores)
            details[q][name] = dict(order=order, **scores)
            if name in service.OBJECTIVE_WEIGHTS and labels[order[0]] == 0:
                best = max(order, key=labels.get)
                failures.append([q, name, order[0], best, order.index(best)+1,
                                 rows[order[0]]["recommended_fee"], p["marketing_budget"]])
        details[q]["labels"] = labels
        details[q]["factors"] = {i: {f["factor"]: f["score"] for f in row["breakdown"]}
                                  for i, row in rows.items()}
    return dict(source=source, creator_count=len(records), grades=dict(Counter(
        y for labels in pools.values() for y in labels.values())), modes=dict(modes),
        unique_creators=len(set().union(*pools.values())), hashes={
            f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in FILES},
        environment=dict(python=platform.python_version(), platform=platform.platform(),
                         threads=os.getenv("OMP_NUM_THREADS"), packages={k: version(k) for k in
                         ["torch", "sentence-transformers", "transformers", "numpy", "scikit-learn"]}),
        latency_ms=dict(cold=cold, cold_semantic=semantic_ms[0],
                        cached_semantic_median=median(cached_semantic),
                        cached_semantic_p95=sorted(cached_semantic)[int(.95*len(cached_semantic))],
                        cached_n=len(timings), cached_median=median(timings),
                        cached_p95=sorted(timings)[int(.95*len(timings))], cached_mean=mean(timings)),
        weights=service.OBJECTIVE_WEIGHTS, summary={k: summary(v) for k, v in groups.items()},
        failures=failures, campaigns=details)


if __name__ == "__main__":
    result = evaluate()
    print(json.dumps(result, sort_keys=True, allow_nan=False))
