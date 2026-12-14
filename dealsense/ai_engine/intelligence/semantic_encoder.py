"""Offline-safe Sentence Transformer semantic encoder for DealSense AI.

Features:
- Uses `sentence-transformers/all-MiniLM-L6-v2` from local artifact directory or local
  HuggingFace cache (`local_files_only=True`) at runtime — never silently downloads from
  the internet during API calls.
- Process-wide singleton model cache protected by a thread lock so repeated requests or
  multiple engine initializations never reload model weights.
- Batch-encodes influencer profile texts with SHA-256 fingerprint validation and on-disk
  `.npz` caching for fast subsequent startups.
- Handles missing/empty descriptions and missing dependencies/models via clean fallback signals.
"""

import hashlib
import logging
import os
import threading
from collections import OrderedDict
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
_ARTIFACTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "artifacts")
LOCAL_MODEL_DIR = os.path.join(_ARTIFACTS, "models", "all-MiniLM-L6-v2")
DEFAULT_EMBEDDING_CACHE_PATH = os.path.join(
    _ARTIFACTS, "influencer_embeddings_minilm.npz"
)
DEFAULT_SEMANTIC_WEIGHTS = {
    "sentence_weight": 0.60,
    "tfidf_weight": 0.40,
}

_MODEL_CACHE: Dict[str, Any] = {}
_MODEL_STATUS_CACHE: Dict[str, str] = {}
_MODEL_LOCK = threading.Lock()


def build_influencer_semantic_text(influencer: Dict[str, Any]) -> str:
    """Builds coherent semantic profile text for an influencer; returns '' if no text exists."""
    parts: List[str] = []
    niche = str(influencer.get("content_niche") or "").strip()
    bio = str(influencer.get("bio") or "").strip()
    content_text = str(influencer.get("content_text") or "").strip()
    recent_caption = str(influencer.get("recent_caption_sample") or "").strip()

    raw_keywords = list(influencer.get("bio_keywords") or ()) + list(
        influencer.get("content_topics") or ()
    )
    kw_str = ", ".join(str(k).strip() for k in raw_keywords if str(k).strip())

    raw_interests = list(influencer.get("audience_interests") or ())
    interests_str = ", ".join(str(i).strip() for i in raw_interests if str(i).strip())

    if niche:
        parts.append(f"Creator niche: {niche}.")
    if bio:
        parts.append(bio if bio.endswith(".") else f"{bio}.")
    if kw_str:
        parts.append(f"Topics: {kw_str}.")
    if interests_str:
        parts.append(f"Audience interests: {interests_str}.")
    if content_text and content_text.lower() not in bio.lower():
        # Include additional content_text context without excessive repetition
        parts.append(content_text)
    if recent_caption:
        parts.append(recent_caption)

    return " ".join(parts).strip()


def build_product_semantic_text(product_profile: Dict[str, Any]) -> str:
    """Builds natural-language semantic query text preserving full product descriptions."""
    name = str(product_profile.get("product_name") or "").strip()
    category = str(
        product_profile.get("primary_influencer_niche")
        or product_profile.get("product_category")
        or ""
    ).strip()
    brand = str(product_profile.get("brand_name") or "").strip()
    desc = str(product_profile.get("product_description") or "").strip()
    objective = str(
        product_profile.get("campaign_objective")
        or product_profile.get("campaign_goal")
        or ""
    ).strip()

    interests = [
        str(x).strip()
        for x in (
            product_profile.get("target_audience_interests")
            or product_profile.get("target_customer_interests")
            or ()
        )
        if str(x).strip()
    ]
    extracted_kw = [
        str(k).strip()
        for k in (
            product_profile.get("extracted_keywords")
            or product_profile.get("keywords")
            or ()
        )
        if str(k).strip()
    ]
    # Add only keywords not already verbatim in desc/name so sentence meaning stays natural
    combined_lower = f"{name} {category} {desc}".lower()
    novel_kw = [k for k in extracted_kw if k.lower() not in combined_lower]

    parts: List[str] = []
    header_bits = [b for b in (name, f"by {brand}" if brand else "", f"in {category}" if category else "") if b]
    if header_bits:
        parts.append(" ".join(header_bits) + ".")
    if desc:
        parts.append(desc if desc.endswith(".") else f"{desc}.")
    if interests:
        parts.append(f"Target audience interests: {', '.join(interests)}.")
    if novel_kw:
        parts.append(f"Key product focus: {', '.join(novel_kw)}.")
    if objective:
        parts.append(f"Campaign goal: {objective}.")

    if not parts:
        cleaned = str(product_profile.get("cleaned_search_text") or "").strip()
        return cleaned
    return " ".join(parts).strip()


def _resolve_model_source(model_name_or_path: Optional[str]) -> Tuple[str, bool]:
    """Returns `(source_identifier, is_local_dir)` preferring existing local artifact dirs."""
    if model_name_or_path:
        if os.path.isdir(model_name_or_path):
            return os.path.abspath(model_name_or_path), True
        return model_name_or_path, False

    if os.path.isdir(LOCAL_MODEL_DIR):
        return os.path.abspath(LOCAL_MODEL_DIR), True

    return DEFAULT_MODEL_NAME, False


def load_local_sentence_transformer(
    model_name_or_path: Optional[str] = None,
    allow_download: bool = False,
) -> Tuple[Optional[Any], str]:
    """Loads a SentenceTransformer strictly offline unless `allow_download=True` is passed explicitly."""
    source, is_local_dir = _resolve_model_source(model_name_or_path)
    cache_key = f"{source}|dl={allow_download}"

    with _MODEL_LOCK:
        if cache_key in _MODEL_CACHE and _MODEL_CACHE[cache_key] is not None:
            return _MODEL_CACHE[cache_key], _MODEL_STATUS_CACHE.get(cache_key, "loaded_cached")

        try:
            from sentence_transformers import SentenceTransformer
        except (ImportError, OSError, RuntimeError) as exc:
            status = f"unavailable_missing_package:{exc}"
            _MODEL_STATUS_CACHE[cache_key] = status
            return None, status

        try:
            if is_local_dir:
                model = SentenceTransformer(source, local_files_only=True)
                status = "loaded_local_dir"
            elif allow_download:
                model = SentenceTransformer(source)
                status = "downloaded_and_loaded"
            else:
                # Never silently hit network at runtime
                model = SentenceTransformer(source, local_files_only=True)
                status = "loaded_local_hf_cache"
            _MODEL_CACHE[cache_key] = model
            _MODEL_STATUS_CACHE[cache_key] = status
            return model, status
        except Exception as exc:
            status = f"unavailable_model_not_cached:{exc.__class__.__name__}"
            logger.warning(
                "Semantic model '%s' could not be loaded offline (%s). Falling back to TF-IDF.",
                source,
                exc,
            )
            _MODEL_STATUS_CACHE[cache_key] = status
            return None, status


def clear_model_cache() -> None:
    """Clears the in-process SentenceTransformer singleton cache (useful in tests)."""
    with _MODEL_LOCK:
        _MODEL_CACHE.clear()
        _MODEL_STATUS_CACHE.clear()


def compute_corpus_fingerprint(
    records: Sequence[Dict[str, Any]],
    texts: Sequence[str],
    model_id: str,
) -> str:
    """Computes a deterministic SHA-256 fingerprint over model ID, creator IDs, and texts."""
    h = hashlib.sha256()
    h.update(model_id.encode("utf-8"))
    h.update(f"|{len(records)}|".encode("utf-8"))
    for rec, text in zip(records, texts):
        cid = str(rec.get("influencer_id") or rec.get("instagram_handle") or "")
        h.update(cid.encode("utf-8", errors="ignore"))
        h.update(b":")
        h.update(text.encode("utf-8", errors="ignore"))
        h.update(b"\n")
    return h.hexdigest()


class SemanticMatcher:
    """Manages cached influencer sentence embeddings, offline query encoding, and similarity."""

    def __init__(
        self,
        model_name_or_path: Optional[str] = None,
        embedding_cache_path: Optional[str] = DEFAULT_EMBEDDING_CACHE_PATH,
        batch_size: int = 64,
        allow_download: bool = False,
    ):
        self.model_name_or_path = model_name_or_path
        self.embedding_cache_path = embedding_cache_path
        self.batch_size = max(1, int(batch_size))
        self.allow_download = allow_download

        self.model: Optional[Any] = None
        self.status: str = "uninitialized"
        self.available: bool = False
        self.embeddings: Optional[np.ndarray] = None
        self.valid_mask: Optional[np.ndarray] = None
        self.loaded_from_disk_cache: bool = False
        self.corpus_fingerprint: Optional[str] = None
        self._query_embedding_cache = OrderedDict()
        self._profile_rows = {}

    def _encode(self, texts: List[str], batch_size: int) -> Optional[np.ndarray]:
        """Keep model failures local so ranking can use its TF-IDF fallback."""
        try:
            vectors = self.model.encode(
                texts, batch_size=batch_size, normalize_embeddings=True,
                convert_to_numpy=True, show_progress_bar=False,
            )
            matrix = np.asarray(vectors, dtype=np.float32)
            if matrix.ndim == 1 and len(texts) == 1:
                matrix = matrix.reshape(1, -1)
            if matrix.ndim != 2 or matrix.shape[0] != len(texts) or not matrix.shape[1]:
                raise ValueError("Invalid embedding shape")
            norms = np.linalg.norm(matrix, axis=1)
            if not np.isfinite(norms).all() or (norms <= 0).any():
                raise ValueError("Invalid embedding norms")
            return matrix / norms[:, None]
        except Exception as exc:
            logger.warning("Semantic inference failed (%s), using TF-IDF", type(exc).__name__)
            return None

    def fit_corpus(
        self,
        records: Sequence[Dict[str, Any]],
        force_recompute: bool = False,
        persist_cache: bool = True,
        reuse_profiles: bool = False,
    ) -> bool:
        """Prepares cached L2-normalized embeddings for all creators in `records`."""
        # Keep only the last live snapshot. Never mix it with a disk-backed corpus.
        reuse = reuse_profiles and not force_recompute and self.embedding_cache_path is None
        previous_model = self.model
        previous = self.embeddings if reuse else None
        rows = self._profile_rows
        self._profile_rows = {}
        self.loaded_from_disk_cache = False
        self.embeddings = self.valid_mask = None
        self.available = False
        if not reuse:
            self._query_embedding_cache.clear()
        if not records:
            self.status = "empty_corpus"
            return False

        self.model, self.status = load_local_sentence_transformer(
            self.model_name_or_path, allow_download=self.allow_download
        )
        if self.model is not previous_model:
            previous = None
            self._query_embedding_cache.clear()
        if self.model is None:
            return False

        texts = [build_influencer_semantic_text(rec) for rec in records]
        resolved_source, _ = _resolve_model_source(self.model_name_or_path)
        model_id = os.path.basename(os.path.normpath(resolved_source)) or DEFAULT_MODEL_NAME
        fingerprint = compute_corpus_fingerprint(records, texts, model_id)
        self.corpus_fingerprint = fingerprint

        if (
            not force_recompute
            and self.embedding_cache_path
            and os.path.exists(self.embedding_cache_path)
        ):
            try:
                with np.load(self.embedding_cache_path, allow_pickle=False) as cached:
                    cached_fp = str(cached["fingerprint"].item())
                    embs = cached["embeddings"]
                    mask = cached["valid_mask"]
                    if (
                        cached_fp == fingerprint
                        and embs.ndim == 2
                        and embs.shape[0] == len(records)
                        and embs.shape[1] == self.model.get_embedding_dimension()
                        and mask.shape == (len(records),)
                        and mask.dtype == np.bool_
                        and np.array_equal(mask, [bool(text) for text in texts])
                        and mask.any()
                        and np.isfinite(embs).all()
                        and np.allclose(np.linalg.norm(embs, axis=1), mask, atol=1e-5)
                    ):
                        self.embeddings = embs.astype(np.float32, copy=False)
                        self.valid_mask = mask.astype(bool, copy=False)
                        self.loaded_from_disk_cache = True
                        self.available = True
                        return True
            except Exception as exc:
                logger.warning("Ignoring unreadable embedding cache '%s': %s", self.embedding_cache_path, exc)

        # Batch-encode non-empty creator descriptions
        non_empty_indices = [i for i, txt in enumerate(texts) if txt]
        valid_mask = np.zeros(len(records), dtype=bool)
        if not non_empty_indices:
            self.status = "no_valid_influencer_descriptions"
            return False

        dim = self.model.get_embedding_dimension()
        full_embs = np.zeros((len(records), dim), dtype=np.float32)
        missing = non_empty_indices
        if reuse:
            missing = []
            for i in non_empty_indices:
                key = hashlib.sha256(texts[i].encode("utf-8")).digest()
                self._profile_rows[key] = i
                if previous is not None and key in rows:
                    full_embs[i] = previous[rows[key]]
                else:
                    missing.append(i)
        if missing:
            encoded = self._encode([texts[i] for i in missing], self.batch_size)
            if encoded is None or encoded.shape[1] != dim:
                self.status = "corpus_inference_failed"
                return False
            full_embs[missing] = encoded
        valid_mask[non_empty_indices] = True

        self.embeddings = full_embs
        self.valid_mask = valid_mask
        self.available = True

        if persist_cache and self.embedding_cache_path and len(records) >= 100:
            try:
                os.makedirs(os.path.dirname(self.embedding_cache_path), exist_ok=True)
                np.savez_compressed(
                    self.embedding_cache_path,
                    fingerprint=np.array(fingerprint),
                    embeddings=full_embs,
                    valid_mask=valid_mask,
                )
            except Exception as exc:
                logger.warning("Could not persist embedding cache '%s': %s", self.embedding_cache_path, exc)

        return True

    def encode_product_query(self, product_profile: Dict[str, Any]) -> Optional[np.ndarray]:
        """Encodes a product profile into a validated L2-normalized embedding vector at request time."""
        if not self.available or self.model is None:
            return None

        query_text = build_product_semantic_text(product_profile)
        if not query_text:
            return None

        cached = self._query_embedding_cache.get(query_text)
        if cached is not None:
            self._query_embedding_cache.move_to_end(query_text)
            return cached

        vec = self._encode([query_text], 1)
        if vec is None or (self.embeddings is not None and vec.shape[1] != self.embeddings.shape[1]):
            return None
        normalized = vec[0]
        self._query_embedding_cache[query_text] = normalized
        if len(self._query_embedding_cache) > 256:
            self._query_embedding_cache.popitem(last=False)
        return normalized

    def compute_similarities(self, product_profile: Dict[str, Any]) -> Tuple[np.ndarray, bool]:
        """Returns normalized `[0.0, 1.0]` semantic similarities for all creators and validity flag."""
        if not self.available or self.embeddings is None or self.valid_mask is None:
            return np.zeros(0, dtype=np.float32), False

        query_vec = self.encode_product_query(product_profile)
        if query_vec is None:
            return np.zeros(self.embeddings.shape[0], dtype=np.float32), False

        raw_cos = self.embeddings @ query_vec
        raw_cos = np.nan_to_num(raw_cos, nan=0.0, posinf=1.0, neginf=0.0)
        # Clamp negative or noisy similarities cleanly into [0.0, 1.0]
        normalized = np.clip(raw_cos, 0.0, 1.0).astype(np.float32, copy=False)
        normalized = np.where(self.valid_mask, normalized, np.float32(0.0))
        return normalized, True


def hybrid_similarity(semantic, lexical, weights=None):
    """Blend normalized cosine scores with the engine's validated weights."""
    weights = DEFAULT_SEMANTIC_WEIGHTS if weights is None else weights
    return np.clip(weights["sentence_weight"] * semantic +
                   weights["tfidf_weight"] * np.asarray(lexical), 0.0, 1.0)


def validate_semantic_weights(weights: Optional[Dict[str, Any]]) -> Dict[str, float]:
    """Validates and normalizes `sentence_weight` and `tfidf_weight` for hybrid matching."""
    if weights is None:
        return dict(DEFAULT_SEMANTIC_WEIGHTS)
    if not isinstance(weights, dict):
        raise ValueError("'semantic_weights' must be a dictionary of non-negative numbers.")

    merged = dict(DEFAULT_SEMANTIC_WEIGHTS)
    for k, v in weights.items():
        if k not in DEFAULT_SEMANTIC_WEIGHTS:
            raise ValueError(f"Unknown semantic weight key '{k}'.")
        if isinstance(v, bool):
            raise ValueError(f"Semantic weight '{k}' must be numeric.")
        try:
            num = float(v)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Semantic weight '{k}' must be numeric.") from exc
        if not np.isfinite(num) or num < 0.0:
            raise ValueError(f"Semantic weight '{k}' must be finite and non-negative.")
        merged[k] = num

    total = sum(merged.values())
    if total <= 0.0:
        raise ValueError("Sum of semantic_weights must be greater than zero.")
    return {k: v / total for k, v in merged.items()}
