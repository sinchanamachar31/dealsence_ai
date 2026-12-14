"""Phase 6.1B tests: Standalone path resolution and batch Performance Intelligence parity."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ai_engine.intelligence.performance_intelligence import (
    _build_enriched_product_context,
    _compute_cohort_er_context,
    analyze_influencer_performance_intelligence,
    build_cohort_er_index,
)
from ai_engine.models.influencer_model import InfluencerPerformanceModel
from ai_engine.path_utils import DEALSENSE_ROOT, resolve_dealsense_path
from ai_engine.recommendation.audience_matcher import prepare_product_matching_context
from ai_engine.recommendation.matching_engine import SmartMatchingEngine


class TestPhase61BPathResolutionAndParity(unittest.TestCase):
    def test_resolve_dealsense_path_across_cwd_and_overrides(self) -> None:
        resolved_default = resolve_dealsense_path(
            default_relative="ai_engine/datasets/processed/unified_influencers.json",
            must_exist=True,
        )
        self.assertTrue(os.path.isabs(resolved_default))
        self.assertTrue(os.path.exists(resolved_default))

        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = os.getcwd()
            try:
                os.chdir(tmp)
                # Default ai_engine relative paths still resolve against DEALSENSE_ROOT
                ds_path = resolve_dealsense_path(
                    "ai_engine/datasets/processed/unified_influencers.json",
                    must_exist=True,
                )
                self.assertEqual(Path(ds_path), Path(resolved_default))

                model_dir_engine = SmartMatchingEngine(enable_semantic=False)
                self.assertEqual(len(model_dir_engine.influencers), 1200)

                perf_model = InfluencerPerformanceModel()
                self.assertIsNotNone(perf_model.model)

                # Explicit custom CWD-relative file override still takes priority
                custom_file = Path(tmp) / "custom_override.json"
                custom_file.write_text("[]", encoding="utf-8")
                self.assertEqual(
                    Path(resolve_dealsense_path("custom_override.json")),
                    custom_file.resolve(),
                )

                # Environment override works when raw_path=None
                prev_env = os.environ.get("DEALSENSE_DATASET_PATH")
                os.environ["DEALSENSE_DATASET_PATH"] = str(custom_file)
                try:
                    self.assertEqual(
                        Path(
                            resolve_dealsense_path(
                                default_relative="ai_engine/datasets/processed/unified_influencers.json",
                                env_var="DEALSENSE_DATASET_PATH",
                            )
                        ),
                        custom_file,
                    )
                finally:
                    if prev_env is None:
                        os.environ.pop("DEALSENSE_DATASET_PATH", None)
                    else:
                        os.environ["DEALSENSE_DATASET_PATH"] = prev_env
            finally:
                os.chdir(old_cwd)

        with self.assertRaises(FileNotFoundError):
            resolve_dealsense_path("__definitely_missing_dataset__.json", must_exist=True)

    def test_standalone_app_loads_from_external_cwd(self) -> None:
        app_abs = str((DEALSENSE_ROOT / "src" / "app.py").resolve())
        with tempfile.TemporaryDirectory() as tmp:
            code = (
                "import importlib.util, sys; "
                f"sys.path.insert(0, {repr(str(DEALSENSE_ROOT))}); "
                f"spec = importlib.util.spec_from_file_location('ds_app', {repr(app_abs)}); "
                "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); "
                "from ai_engine.api.routes import engine; "
                "print(len(engine.influencers))"
            )
            res = subprocess.run(
                [sys.executable, "-c", code],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout.strip().splitlines()[-1], "1200")

    def test_cohort_er_index_and_batch_relevance_exact_parity(self) -> None:
        engine = SmartMatchingEngine(enable_semantic=True)
        cohort = engine.influencers[:150]
        cohort_idx = build_cohort_er_index(cohort)

        for inf in cohort[:30]:
            er_val = float(inf.get("engagement_rate") or 0.0)
            naive = _compute_cohort_er_context(inf, er_val, cohort)
            indexed = _compute_cohort_er_context(inf, er_val, cohort, cohort_er_index=cohort_idx)
            self.assertEqual(naive, indexed)

        prod = {
            "product_name": "BarrierGlow Ceramide Serum",
            "product_category": "Beauty & Skincare",
            "product_description": "Gentle ceramide hydration serum for sensitive skincare.",
        }
        enriched = _build_enriched_product_context(prod)
        pre_prod_ctx = prepare_product_matching_context(enriched)
        sample_creators = engine.influencers[:25]
        sample_ids = {c["influencer_id"] for c in sample_creators}

        rel_batch = engine.compute_content_relevance_batch(
            enriched,
            candidate_ids=sample_ids,
            candidate_source="synthetic_dataset",
        )
        for creator in sample_creators:
            cid = creator["influencer_id"]
            unbatched = analyze_influencer_performance_intelligence(
                creator,
                product=prod,
                matching_engine=engine,
                cohort_influencers=cohort,
            )
            batched = analyze_influencer_performance_intelligence(
                creator,
                product=prod,
                matching_engine=engine,
                cohort_influencers=cohort,
                anomaly_report=engine.get_cached_anomaly_report(creator),
                _pre_enriched_product=enriched,
                _pre_prod_ctx=pre_prod_ctx,
                _cohort_er_index=cohort_idx,
                _content_relevance_override=rel_batch[cid],
            )
            self.assertEqual(unbatched, batched)


if __name__ == "__main__":
    unittest.main()
