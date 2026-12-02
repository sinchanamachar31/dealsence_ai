"""Explicit offline model setup script for DealSense AI Sentence Transformers.

Downloads `sentence-transformers/all-MiniLM-L6-v2` into `ai_engine/artifacts/models/all-MiniLM-L6-v2`
and precomputes cached influencer embeddings (`ai_engine/artifacts/influencer_embeddings_minilm.npz`)
so runtime API calls never require internet access.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ai_engine.intelligence.semantic_encoder import (
    DEFAULT_EMBEDDING_CACHE_PATH,
    DEFAULT_MODEL_NAME,
    LOCAL_MODEL_DIR,
    SemanticMatcher,
)

DEFAULT_DATASET_PATH = os.path.join(
    "ai_engine", "datasets", "processed", "unified_influencers.json"
)


def setup_local_model(
    model_name: str = DEFAULT_MODEL_NAME,
    local_dir: str = LOCAL_MODEL_DIR,
    dataset_path: str = DEFAULT_DATASET_PATH,
    cache_path: str = DEFAULT_EMBEDDING_CACHE_PATH,
) -> None:
    from sentence_transformers import SentenceTransformer

    os.makedirs(local_dir, exist_ok=True)
    print(f"[setup] Loading/downloading '{model_name}'...")
    model = SentenceTransformer(model_name)
    model.save(local_dir)
    print(f"[setup] Saved offline model files to: {os.path.abspath(local_dir)}")

    if os.path.exists(dataset_path):
        with open(dataset_path, "r", encoding="utf-8") as fh:
            records = json.load(fh)
        matcher = SemanticMatcher(
            model_name_or_path=local_dir,
            embedding_cache_path=cache_path,
            batch_size=64,
            allow_download=False,
        )
        ok = matcher.fit_corpus(records, force_recompute=True, persist_cache=True)
        print(
            f"[setup] Precomputed embeddings for {len(records)} creators -> ok={ok}, "
            f"shape={None if matcher.embeddings is None else matcher.embeddings.shape}, "
            f"cache={os.path.abspath(cache_path)}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Setup local offline MiniLM model and cache.")
    parser.add_argument("--model", default=DEFAULT_MODEL_NAME)
    parser.add_argument("--local-dir", default=LOCAL_MODEL_DIR)
    parser.add_argument("--dataset", default=DEFAULT_DATASET_PATH)
    parser.add_argument("--cache-path", default=DEFAULT_EMBEDDING_CACHE_PATH)
    args = parser.parse_args()
    setup_local_model(
        model_name=args.model,
        local_dir=args.local_dir,
        dataset_path=args.dataset,
        cache_path=args.cache_path,
    )


if __name__ == "__main__":
    main()
