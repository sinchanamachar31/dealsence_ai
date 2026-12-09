import asyncio
import json
import os
import statistics
import sys
import time
from typing import Any, Dict, List, Optional

import httpx
import psutil

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ai_engine.recommendation.matching_engine import SmartMatchingEngine
from src.app import app

EVAL_PRODUCTS_PATH = "ai_engine/datasets/evaluation/evaluation_products.json"

FALLBACK_PRODUCTS = [
    {
        "product_id": "perf_01",
        "product_name": "Noise Pulse 2 Smartwatch",
        "product_category": "Technology & Gadgets",
        "product_description": "Fitness tracking smartwatch with Bluetooth calling, AMOLED display, and 100 sports modes.",
        "brand_name": "Noise",
        "target_customer_age": "18-34",
        "target_customer_gender": "all",
        "target_customer_interests": ["smartwatch", "gadgets", "wearables", "tech review"],
        "target_location": "India",
        "marketing_budget": 50000.0,
    }
]


def _load_test_products() -> List[Dict[str, Any]]:
    if os.path.exists(EVAL_PRODUCTS_PATH):
        with open(EVAL_PRODUCTS_PATH, "r", encoding="utf-8") as f:
            items = json.load(f)
        if items:
            return items
    return FALLBACK_PRODUCTS


def _latency_summary(latencies_ms: List[float]) -> Dict[str, float]:
    ordered = sorted(latencies_ms)
    p95_idx = min(len(ordered) - 1, int(0.95 * len(ordered)))
    return {
        "average_ms": round(statistics.mean(latencies_ms), 2),
        "median_p50_ms": round(statistics.median(latencies_ms), 2),
        "percentile_95_p95_ms": round(ordered[p95_idx], 2),
        "min_ms": round(min(latencies_ms), 2),
        "max_ms": round(max(latencies_ms), 2),
    }


def benchmark_engine_diverse_products(
    engine: SmartMatchingEngine,
    products: List[Dict[str, Any]],
    rounds: int = 3,
) -> Dict[str, Any]:
    """Benchmarks SmartMatchingEngine.recommend() across diverse product inputs & constraints."""
    latencies_ms: List[float] = []
    per_scenario: List[Dict[str, Any]] = []
    error_count = 0

    bench_start = time.perf_counter()
    for prod in products:
        prod_latencies: List[float] = []
        last_count = 0
        for r_idx in range(rounds):
            strict = (r_idx % 2 == 1)
            t0 = time.perf_counter()
            try:
                recs = engine.recommend(
                    product_profile=prod,
                    top_k=10,
                    strict_budget=strict,
                )
                last_count = len(recs)
            except Exception:
                error_count += 1
            t1 = time.perf_counter()
            dt = (t1 - t0) * 1000.0
            latencies_ms.append(dt)
            prod_latencies.append(dt)

        per_scenario.append({
            "product_id": prod.get("product_id"),
            "product_category": prod.get("product_category"),
            "marketing_budget": prod.get("marketing_budget"),
            "avg_ms": round(statistics.mean(prod_latencies), 2),
            "last_returned_count": last_count,
        })

    total_sec = max(0.001, time.perf_counter() - bench_start)
    total_reqs = len(latencies_ms)

    return {
        "total_requests": total_reqs,
        "unique_products": len(products),
        "rounds_per_product": rounds,
        "latency_ms": _latency_summary(latencies_ms),
        "throughput_req_per_sec": round(total_reqs / total_sec, 2),
        "error_count": error_count,
        "error_rate_pct": round((error_count / max(1, total_reqs)) * 100.0, 2),
        "per_product_summary": per_scenario,
    }


def benchmark_error_handling(engine: SmartMatchingEngine) -> Dict[str, Any]:
    """Verifies graceful error handling on malformed and incomplete inputs."""
    cases = [
        ("non_dict_profile", "not_a_dict"),
        ("missing_product_name", {"product_category": "Tech", "product_description": "Desc"}),
        ("empty_description", {"product_name": "Test", "product_category": "Tech", "product_description": "  "}),
        ("negative_budget", {"product_name": "Test", "product_category": "Tech", "product_description": "Desc", "budget": -100}),
        ("invalid_tier", {"product_name": "Test", "product_category": "Tech", "product_description": "Desc", "preferred_tier": "ultra"}),
    ]
    passed = 0
    details = []
    for name, payload in cases:
        try:
            engine.recommend(payload)  # type: ignore[arg-type]
            details.append({"case": name, "handled": False, "error": "No exception raised"})
        except ValueError as exc:
            passed += 1
            details.append({"case": name, "handled": True, "message": str(exc)})
        except Exception as exc:
            details.append({"case": name, "handled": False, "error": f"Unexpected {type(exc).__name__}: {exc}"})

    return {
        "engine_validation_cases_tested": len(cases),
        "engine_validation_cases_passed": passed,
        "details": details,
    }


async def benchmark_api_endpoints(products: List[Dict[str, Any]], api_iterations: int = 15) -> Dict[str, Any]:
    """Benchmarks live FastAPI ASGI endpoints and HTTP error responses."""
    transport = httpx.ASGITransport(app=app)
    endpoint_latencies: Dict[str, List[float]] = {
        "GET /health": [],
        "POST /analyze-product": [],
        "POST /analyze-influencer": [],
        "POST /recommend-influencers": [],
    }
    api_errors = 0

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        api_start = time.perf_counter()

        for i in range(api_iterations):
            prod = products[i % len(products)]
            payload_prod = {
                "product_name": prod["product_name"],
                "product_category": prod["product_category"],
                "product_description": prod["product_description"],
                "brand_name": prod.get("brand_name", "Generic"),
                "target_customer_age": prod.get("target_customer_age", "18-34"),
                "target_customer_gender": prod.get("target_customer_gender", "all"),
                "target_customer_interests": prod.get("target_customer_interests", []),
                "target_location": prod.get("target_location", "India"),
                "marketing_budget": prod.get("marketing_budget", 50000.0),
                "preferred_influencer_type": "any",
            }

            # 1. GET /health
            t0 = time.perf_counter()
            r_h = await client.get("/health")
            endpoint_latencies["GET /health"].append((time.perf_counter() - t0) * 1000.0)
            if r_h.status_code != 200:
                api_errors += 1

            # 2. POST /analyze-product
            t0 = time.perf_counter()
            r_ap = await client.post("/analyze-product", json=payload_prod)
            endpoint_latencies["POST /analyze-product"].append((time.perf_counter() - t0) * 1000.0)
            if r_ap.status_code != 200:
                api_errors += 1

            # 3. POST /analyze-influencer
            t0 = time.perf_counter()
            r_ai = await client.post("/analyze-influencer", json={"influencer_id": "inf_1001"})
            endpoint_latencies["POST /analyze-influencer"].append((time.perf_counter() - t0) * 1000.0)
            if r_ai.status_code != 200:
                api_errors += 1

            # 4. POST /recommend-influencers
            t0 = time.perf_counter()
            r_rec = await client.post(
                "/recommend-influencers",
                json={"product": payload_prod, "top_k": 10, "strict_budget": False},
            )
            endpoint_latencies["POST /recommend-influencers"].append((time.perf_counter() - t0) * 1000.0)
            if r_rec.status_code != 200:
                api_errors += 1

        total_api_sec = max(0.001, time.perf_counter() - api_start)

        # HTTP Error handling probes
        err_missing = await client.post("/recommend-influencers", json={"top_k": 5})
        err_invalid = await client.post(
            "/recommend-influencers",
            json={"product": {"product_name": "X", "product_category": "Tech", "product_description": "D", "marketing_budget": -50}},
        )
        err_not_found = await client.post(
            "/compare-influencers",
            json={
                "influencer_id_a": "does_not_exist",
                "influencer_id_b": "inf_1001",
                "product": payload_prod,
            },
        )

    total_api_reqs = sum(len(v) for v in endpoint_latencies.values())
    rec_latencies = endpoint_latencies["POST /recommend-influencers"]
    return {
        "api_iterations": api_iterations,
        "total_api_requests": total_api_reqs,
        "overall_api_throughput_req_per_sec": round(total_api_reqs / total_api_sec, 2),
        "recommend_endpoint_throughput_req_per_sec": round(
            len(rec_latencies) / max(0.001, sum(rec_latencies) / 1000.0), 2
        ),
        "api_error_count": api_errors,
        "endpoints_ms": {ep: _latency_summary(vals) for ep, vals in endpoint_latencies.items()},
        "http_error_handling": {
            "missing_product_status": err_missing.status_code,
            "negative_budget_status": err_invalid.status_code,
            "missing_influencer_compare_status": err_not_found.status_code,
        },
    }


def benchmark_multimode_latency(
    external_candidates: List[Dict[str, Any]],
    products: List[Dict[str, Any]],
    warm_rounds: int = 3,
    engine: Optional[SmartMatchingEngine] = None,
) -> Dict[str, Any]:
    """Benchmarks cold-start and warm latencies across synthetic_dataset, instagram_backend, and combined."""
    process = psutil.Process(os.getpid())
    mem_before_init_mb = process.memory_info().rss / (1024 * 1024)

    init_ms = 0.0
    if engine is None:
        t0 = time.perf_counter()
        engine = SmartMatchingEngine(
            dataset_path="ai_engine/datasets/processed/unified_influencers.json",
            nlp_model_path="ai_engine/artifacts/nlp_vectorizer.joblib",
        )
        init_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    mem_after_init_mb = process.memory_info().rss / (1024 * 1024)
    sample_products = products[: min(5, len(products))] or FALLBACK_PRODUCTS

    mode_results: Dict[str, Dict[str, Any]] = {}
    for source_mode in ("synthetic_dataset", "instagram_backend", "combined"):
        ext_arg = external_candidates if source_mode in {"instagram_backend", "combined"} else None

        # Cold first request (populating ad-hoc/query caches for this mode)
        t_cold_0 = time.perf_counter()
        cold_recs = engine.recommend(
            product_profile=sample_products[0],
            top_k=10,
            strict_budget=False,
            external_candidates=ext_arg,
            candidate_source=source_mode,
        )
        cold_ms = round((time.perf_counter() - t_cold_0) * 1000.0, 2)

        # Warm requests across products & rounds
        warm_latencies_ms: List[float] = []
        warm_t0 = time.perf_counter()
        for _ in range(warm_rounds):
            for prod in sample_products:
                t0 = time.perf_counter()
                engine.recommend(
                    product_profile=prod,
                    top_k=10,
                    strict_budget=False,
                    external_candidates=ext_arg,
                    candidate_source=source_mode,
                )
                warm_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        warm_total_sec = max(0.001, time.perf_counter() - warm_t0)

        candidate_count = (
            len(engine.influencers)
            if source_mode == "synthetic_dataset"
            else (
                len(external_candidates)
                if source_mode == "instagram_backend"
                else len(engine.influencers) + len(external_candidates)
            )
        )
        mode_results[source_mode] = {
            "candidate_pool_size": candidate_count,
            "cold_first_request_ms": cold_ms,
            "warm_request_count": len(warm_latencies_ms),
            "warm_latency_ms": _latency_summary(warm_latencies_ms),
            "warm_throughput_req_per_sec": round(len(warm_latencies_ms) / warm_total_sec, 2),
            "sample_returned_count": len(cold_recs),
        }

    mem_final_mb = process.memory_info().rss / (1024 * 1024)
    return {
        "benchmark_type": "PHASE3_MULTIMODE_PERFORMANCE_BENCHMARK",
        "synthetic_dataset_size": len(engine.influencers),
        "instagram_candidates_size": len(external_candidates),
        "engine_init_ms": init_ms,
        "memory_usage_mb": {
            "initial_rss_mb": round(mem_before_init_mb, 2),
            "after_init_rss_mb": round(mem_after_init_mb, 2),
            "final_rss_mb": round(mem_final_mb, 2),
            "benchmark_delta_mb": round(mem_final_mb - mem_after_init_mb, 2),
        },
        "modes": mode_results,
    }


def run_system_performance_benchmark(
    rounds_per_product: int = 3,
    api_iterations: int = 15,
    report_path: str = "ai_engine/evaluation/system_performance_report.json",
) -> Dict[str, Any]:
    process = psutil.Process(os.getpid())
    mem_initial_mb = process.memory_info().rss / (1024 * 1024)

    t_init_0 = time.perf_counter()
    engine = SmartMatchingEngine(
        dataset_path="ai_engine/datasets/processed/unified_influencers.json",
        nlp_model_path="ai_engine/artifacts/nlp_vectorizer.joblib",
    )
    init_ms = (time.perf_counter() - t_init_0) * 1000.0
    mem_after_init_mb = process.memory_info().rss / (1024 * 1024)

    products = _load_test_products()
    engine_bench = benchmark_engine_diverse_products(engine, products, rounds=rounds_per_product)
    error_bench = benchmark_error_handling(engine)
    api_bench = asyncio.run(benchmark_api_endpoints(products, api_iterations=api_iterations))

    mem_final_mb = process.memory_info().rss / (1024 * 1024)

    report = {
        "benchmark_type": "PHASE5_ENGINE_AND_API_PERFORMANCE_AUDIT",
        "dataset_candidate_pool": len(engine.influencers),
        "engine_init_ms": round(init_ms, 2),
        "engine_recommendation_benchmark": engine_bench,
        "api_endpoint_benchmark": api_bench,
        "error_handling_audit": error_bench,
        "memory_usage_mb": {
            "initial_rss_mb": round(mem_initial_mb, 2),
            "after_model_and_data_load_rss_mb": round(mem_after_init_mb, 2),
            "final_rss_mb": round(mem_final_mb, 2),
            "benchmark_delta_mb": round(mem_final_mb - mem_after_init_mb, 2),
        },
    }

    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("=== Phase 5 System Performance Results ===")
    print(f"Engine Init: {report['engine_init_ms']} ms")
    print(f"Engine Avg Recommendation Latency: {engine_bench['latency_ms']['average_ms']} ms (p95: {engine_bench['latency_ms']['percentile_95_p95_ms']} ms)")
    print(f"Engine Throughput: {engine_bench['throughput_req_per_sec']} req/sec")
    print(f"POST /recommend-influencers Avg: {api_bench['endpoints_ms']['POST /recommend-influencers']['average_ms']} ms")
    print(f"Final Process RSS Memory: {report['memory_usage_mb']['final_rss_mb']} MB")
    print(f"Engine Validation Cases Passed: {error_bench['engine_validation_cases_passed']}/{error_bench['engine_validation_cases_tested']}")

    return report


if __name__ == "__main__":
    run_system_performance_benchmark()
