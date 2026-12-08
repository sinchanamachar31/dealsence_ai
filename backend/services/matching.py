import logging
import math
import os
import re
from datetime import datetime, timezone
from importlib import import_module
from statistics import mean, pstdev
from typing import Any, Protocol, cast

from sqlalchemy.orm import Session

from backend.models.core_models import CreatorPromotionListing
from backend.models.sim_models import SimComment, SimContent, SimCreator


LOGGER = logging.getLogger(__name__)
OBJECTIVE_WEIGHTS = {
    "max_reach": {
        "audience_relevance": 0.78,
        "creator_product_compatibility": 0.07,
        "deal_quality": 0.03,
        "historical_performance": 0.10,
        "budget_compatibility": 0.02,
    },
    "min_cost_per_click": {
        "audience_relevance": 0.03,
        "creator_product_compatibility": 0.03,
        "deal_quality": 0.02,
        "historical_performance": 0.02,
        "budget_compatibility": 0.90,
    },
    "max_engagement": {
        "audience_relevance": 0.08,
        "creator_product_compatibility": 0.07,
        "deal_quality": 0.05,
        "historical_performance": 0.68,
        "budget_compatibility": 0.12,
    },
}

_SENTENCE_MODEL: Any = None
_SENTENCE_MODEL_ATTEMPTED = False
_TFIDF_FALLBACK_LOGGED = False


class CreatorRecord(Protocol):
    id: int
    bio: str | None


class ContentRecord(Protocol):
    id: int
    creator_id: int


class CommentRecord(Protocol):
    content_id: int
    text: str


class ListingRecord(Protocol):
    sim_creator_id: int
    creator_handle: str
    creator_name: str
    niche: str
    followers: int
    engagement_rate: float
    promotion_fit_score: float
    recommended_fee: float
    available_for_promo: bool
    updated_at: datetime | None


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return words + [f"{left}_{right}" for left, right in zip(words, words[1:])]


def _tfidf_cosine_scores(query: str, documents: list[str]) -> list[float]:
    tokenized = [_tokens(query), *[_tokens(document) for document in documents]]
    document_frequency: dict[str, int] = {}
    for terms in tokenized:
        for term in set(terms):
            document_frequency[term] = document_frequency.get(term, 0) + 1

    document_count = len(tokenized)

    def vector(terms: list[str]) -> dict[str, float]:
        frequencies: dict[str, int] = {}
        for term in terms:
            frequencies[term] = frequencies.get(term, 0) + 1
        return {
            term: (1.0 + math.log(count))
            * (math.log((document_count + 1) / (document_frequency[term] + 1)) + 1.0)
            for term, count in frequencies.items()
        }

    query_vector = vector(tokenized[0])
    query_norm = math.sqrt(sum(value * value for value in query_vector.values()))
    scores = []
    for terms in tokenized[1:]:
        document_vector = vector(terms)
        document_norm = math.sqrt(sum(value * value for value in document_vector.values()))
        if query_norm == 0.0 or document_norm == 0.0:
            scores.append(0.0)
            continue
        dot_product = sum(
            value * document_vector.get(term, 0.0)
            for term, value in query_vector.items()
        )
        scores.append(max(0.0, min(1.0, dot_product / (query_norm * document_norm))))
    return scores


def _sentence_similarity_scores(query: str, documents: list[str]) -> list[float] | None:
    global _SENTENCE_MODEL, _SENTENCE_MODEL_ATTEMPTED, _TFIDF_FALLBACK_LOGGED

    if not _SENTENCE_MODEL_ATTEMPTED:
        _SENTENCE_MODEL_ATTEMPTED = True
        try:
            sentence_transformers = import_module("sentence_transformers")
            model_class = getattr(sentence_transformers, "SentenceTransformer")
            model_name = os.getenv("DEALSENSE_SENTENCE_MODEL", "all-MiniLM-L6-v2")
            _SENTENCE_MODEL = model_class(model_name)
            LOGGER.info("Creator matching semantic engine: sentence-transformers (%s)", model_name)
        except ImportError:
            _SENTENCE_MODEL = None
        except Exception as error:
            _SENTENCE_MODEL = None
            LOGGER.warning("Could not load sentence-transformers model; using TF-IDF cosine: %s", error)

    if _SENTENCE_MODEL is None:
        if not _TFIDF_FALLBACK_LOGGED:
            LOGGER.warning(
                "Creator matching semantic engine: local TF-IDF cosine fallback "
                "(sentence-transformers is unavailable)."
            )
            _TFIDF_FALLBACK_LOGGED = True
        return None

    try:
        vectors = _SENTENCE_MODEL.encode(
            [query, *documents],
            normalize_embeddings=True,
        )
        query_vector = vectors[0]
        return [
            max(0.0, min(1.0, sum(float(a) * float(b) for a, b in zip(query_vector, vector))))
            for vector in vectors[1:]
        ]
    except Exception as error:
        LOGGER.warning("Sentence embedding failed; using TF-IDF cosine: %s", error)
        _SENTENCE_MODEL = None
        if not _TFIDF_FALLBACK_LOGGED:
            LOGGER.warning("Creator matching semantic engine: local TF-IDF cosine fallback.")
            _TFIDF_FALLBACK_LOGGED = True
        return None


def _category_score(category: str, niche: str) -> float:
    category_tokens = set(_tokens(category))
    niche_tokens = set(_tokens(niche))
    if not category_tokens or not niche_tokens:
        return 0.0
    overlap = len(category_tokens.intersection(niche_tokens))
    return 100.0 * overlap / len(category_tokens)


def _utc_naive_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _evidence(
    creator: CreatorRecord | None,
    listing: ListingRecord,
    comments: list[CommentRecord],
    engagement_z_score: float,
) -> tuple[dict[str, Any], list[str]]:
    missing_fields = []
    missing_evidence = []
    if creator is None:
        missing_fields.append("creator_profile")
        missing_evidence.append("The simulated creator profile is unavailable.")
    if creator is None or not (creator.bio or "").strip():
        missing_fields.append("creator_bio")
        missing_evidence.append("The creator biography is missing.")
    if not comments:
        missing_fields.append("audience_comments")
        missing_evidence.append("No audience comments are available for this creator.")
    if listing.updated_at is None:
        missing_fields.append("listing_updated_at")
        missing_evidence.append("The creator listing has no update timestamp.")

    updated_at = listing.updated_at
    stale = False
    if updated_at is not None:
        if updated_at.tzinfo is not None:
            updated_at = updated_at.replace(tzinfo=None)
        stale = (_utc_naive_now() - updated_at).days > 30
        if stale:
            missing_evidence.append("The creator listing is more than 30 days old.")

    anomaly_flags = []
    if stale:
        anomaly_flags.append(
            {
                "type": "stale_data",
                "message": "Creator listing data is more than 30 days old.",
            }
        )
    if abs(engagement_z_score) >= 3.0:
        anomaly_flags.append(
            {
                "type": "engagement_z_score",
                "z_score": round(engagement_z_score, 2),
                "message": "Engagement rate is an extreme outlier versus current creator listings.",
            }
        )

    if anomaly_flags or stale or len(missing_fields) >= 2:
        confidence = "low"
    elif missing_fields:
        confidence = "medium"
    else:
        confidence = "high"

    return (
        {
            "data_source": "CreatorPromotionListing + SimCreator + SimContent + SimComment",
            "last_updated": (
                listing.updated_at.isoformat()
                if listing.updated_at is not None else None
            ),
            "missing_fields": missing_fields,
            "anomaly_flags": anomaly_flags,
            "evidence_confidence": confidence,
        },
        missing_evidence,
    )


def _candidate_data(
    core_db: Session,
    sim_db: Session,
) -> tuple[list[ListingRecord], dict[int, CreatorRecord], dict[int, list[CommentRecord]]]:
    listing_rows = (
        core_db.query(CreatorPromotionListing)
        .filter(CreatorPromotionListing.available_for_promo.is_(True))
        .order_by(CreatorPromotionListing.id.asc())
        .all()
    )
    listings = cast(list[ListingRecord], listing_rows)
    creator_ids = [listing.sim_creator_id for listing in listings]
    creator_rows = (
        sim_db.query(SimCreator).filter(SimCreator.id.in_(creator_ids)).all()
        if creator_ids else []
    )
    creator_records = cast(list[CreatorRecord], creator_rows)
    creators = {creator.id: creator for creator in creator_records}
    content_rows = (
        sim_db.query(SimContent).filter(SimContent.creator_id.in_(creator_ids)).all()
        if creator_ids else []
    )
    contents = cast(list[ContentRecord], content_rows)
    content_ids = [content.id for content in contents]
    creator_by_content_id = {content.id: content.creator_id for content in contents}
    comment_rows = (
        sim_db.query(SimComment).filter(SimComment.content_id.in_(content_ids)).all()
        if content_ids else []
    )
    comments = cast(list[CommentRecord], comment_rows)
    comments_by_creator: dict[int, list[CommentRecord]] = {}
    for comment in comments:
        creator_id = creator_by_content_id.get(comment.content_id)
        if creator_id is not None:
            comments_by_creator.setdefault(creator_id, []).append(comment)
    return listings, creators, comments_by_creator


def _validate_weights(weights: dict[str, float]) -> dict[str, float]:
    factor_names = set(OBJECTIVE_WEIGHTS["max_reach"])
    if set(weights) != factor_names:
        raise ValueError(f"Weights must contain exactly: {', '.join(sorted(factor_names))}.")
    if any(not math.isfinite(value) or value < 0 for value in weights.values()):
        raise ValueError("Weights must be finite non-negative numbers.")
    if not math.isclose(sum(weights.values()), 1.0, abs_tol=0.001):
        raise ValueError("Weights must sum to 1.")
    return weights


def rank_creators(
    product_name: str,
    category: str,
    description: str,
    budget: float,
    objective: str,
    top_k: int,
    core_db: Session,
    sim_db: Session,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    listings, creators, comments_by_creator = _candidate_data(core_db, sim_db)
    selected_weights = _validate_weights(weights) if weights is not None else OBJECTIVE_WEIGHTS[objective]
    product_query = f"{product_name} {category} {description}".strip()
    semantic_documents = []
    for listing in listings:
        creator = creators.get(listing.sim_creator_id)
        comment_text = " ".join(
            comment.text for comment in comments_by_creator.get(listing.sim_creator_id, [])
        )
        semantic_documents.append(
            f"{listing.niche} {(creator.bio if creator else '')} {comment_text}".strip()
        )
    semantic_scores = _sentence_similarity_scores(product_query, semantic_documents)
    embedding_engine = "sentence-transformers" if semantic_scores is not None else "tfidf_cosine"
    if semantic_scores is None:
        semantic_scores = _tfidf_cosine_scores(product_query, semantic_documents)

    follower_counts = [max(0, listing.followers or 0) for listing in listings]
    sorted_followers = sorted(follower_counts)
    engagement_rates = [float(listing.engagement_rate or 0.0) for listing in listings]
    engagement_mean = mean(engagement_rates) if engagement_rates else 0.0
    engagement_deviation = pstdev(engagement_rates) if len(engagement_rates) > 1 else 0.0
    results = []

    for index, listing in enumerate(listings):
        creator = creators.get(listing.sim_creator_id)
        comments = comments_by_creator.get(listing.sim_creator_id, [])
        followers = max(0, listing.followers or 0)
        lower_followers = sum(value < followers for value in sorted_followers)
        reach_percentile = 100.0 * lower_followers / max(1, len(sorted_followers) - 1)
        category_match = _category_score(category, listing.niche)
        # All factors use 0-100 scores; objective weights alone shape the final match score.
        factors = {
            "audience_relevance": 0.55 * category_match + 0.45 * reach_percentile,
            "creator_product_compatibility": 100.0 * semantic_scores[index],
            "deal_quality": max(0.0, min(100.0, float(listing.promotion_fit_score or 0.0))),
            "historical_performance": max(
                0.0,
                min(100.0, float(listing.engagement_rate or 0.0) * 1000.0),
            ),
            "budget_compatibility": (
                100.0 if budget <= 0 and listing.recommended_fee <= 0
                else 0.0 if budget <= 0
                else max(0.0, 100.0 * (1.0 - float(listing.recommended_fee or 0.0) / budget))
            ),
        }
        contribution_rows = [
            {
                "factor": factor,
                "score": round(score, 2),
                "weight": selected_weights[factor],
                "contribution": round(score * selected_weights[factor], 2),
            }
            for factor, score in factors.items()
        ]
        match_score = sum(row["contribution"] for row in contribution_rows)
        engagement = engagement_rates[index]
        z_score = (
            (engagement - engagement_mean) / engagement_deviation
            if engagement_deviation > 0 else 0.0
        )
        evidence, missing_evidence = _evidence(
            creator,
            listing,
            comments,
            z_score,
        )
        strongest_factors = sorted(
            contribution_rows,
            key=lambda row: row["contribution"],
            reverse=True,
        )[:2]
        explanation = (
            f"Ranked for {objective.replace('_', ' ')}: strongest weighted support came from "
            f"{strongest_factors[0]['factor'].replace('_', ' ')} and "
            f"{strongest_factors[1]['factor'].replace('_', ' ')}. "
            f"Category fit is {category_match:.0f}/100; estimated fee is "
            f"{float(listing.recommended_fee or 0.0):.0f} against a budget of {budget:.0f}."
        )
        results.append(
            {
                "sim_creator_id": listing.sim_creator_id,
                "creator_handle": listing.creator_handle,
                "creator_name": listing.creator_name,
                "niche": listing.niche,
                "followers": followers,
                "engagement_rate": engagement,
                "recommended_fee": float(listing.recommended_fee or 0.0),
                "match_score": round(match_score, 2),
                "breakdown": contribution_rows,
                "explanation": explanation,
                "missing_evidence": missing_evidence,
                "evidence": evidence,
            }
        )

    # Evidence confidence stays separate from the weighted creator-match score.
    results.sort(
        key=lambda item: (-item["match_score"], item["sim_creator_id"]),
    )
    for rank, result in enumerate(results, start=1):
        result["rank"] = rank
    return {
        "objective": objective,
        "weights": selected_weights,
        "embedding_engine": embedding_engine,
        "results": results[:top_k],
    }


def compare_rankings(
    before: dict[str, Any],
    after: dict[str, Any],
) -> list[dict[str, Any]]:
    before_by_id = {item["sim_creator_id"]: item for item in before["results"]}
    after_by_id = {item["sim_creator_id"]: item for item in after["results"]}
    changes = []
    for creator_id in set(before_by_id).union(after_by_id):
        old = before_by_id.get(creator_id)
        new = after_by_id.get(creator_id)
        old_factors = {item["factor"]: item for item in old["breakdown"]} if old else {}
        new_factors = {item["factor"]: item for item in new["breakdown"]} if new else {}
        factor_changes = {
            factor: {
                "score_delta": round(
                    new_factors.get(factor, {}).get("score", 0.0)
                    - old_factors.get(factor, {}).get("score", 0.0),
                    2,
                ),
                "contribution_delta": round(
                    new_factors.get(factor, {}).get("contribution", 0.0)
                    - old_factors.get(factor, {}).get("contribution", 0.0),
                    2,
                ),
            }
            for factor in OBJECTIVE_WEIGHTS["max_reach"]
        }
        changes.append(
            {
                "sim_creator_id": creator_id,
                "old_rank": old["rank"] if old else None,
                "new_rank": new["rank"] if new else None,
                "rank_delta": (
                    old["rank"] - new["rank"]
                    if old and new else None
                ),
                "factor_changes": factor_changes,
            }
        )
    return sorted(
        changes,
        key=lambda item: (
            item["new_rank"] is None,
            item["new_rank"] or float("inf"),
        ),
    )


def category_baseline(
    category: str,
    top_k: int,
    core_db: Session,
) -> dict[str, Any]:
    listing_rows = (
        core_db.query(CreatorPromotionListing)
        .filter(CreatorPromotionListing.available_for_promo.is_(True))
        .all()
    )
    listings = cast(list[ListingRecord], listing_rows)
    results = []
    for listing in listings:
        score = _category_score(category, listing.niche)
        results.append(
            {
                "sim_creator_id": listing.sim_creator_id,
                "creator_handle": listing.creator_handle,
                "creator_name": listing.creator_name,
                "niche": listing.niche,
                "category_score": round(score, 2),
                "category_relevant": score >= 99.99,
            }
        )
    results.sort(
        key=lambda item: (
            not item["category_relevant"],
            -item["category_score"],
            item["sim_creator_id"],
        )
    )
    for rank, result in enumerate(results, start=1):
        result["rank"] = rank
    return {"category": category, "results": results[:top_k]}
