# DealSense AI API reference

Run the API with `uvicorn backend.main:app --reload`. Interactive OpenAPI docs
are available at `/docs`.

All examples use JSON unless the request has no body. IDs and generated values
in example responses are illustrative.

## Health

### `GET /`

Request: `GET /`

Response:

```json
{"status": "ok", "service": "DealSense AI Simulation Backend"}
```

## Simulation (`/api/sim`)

### `GET /api/sim/creators`

Optional query parameters: `search`, `niche`, `is_demo`, `demo_only`, `limit`.

Request: `GET /api/sim/creators?niche=Healthy%20Food%20%26%20Nutrition&limit=1`

Response:

```json
[
  {
    "id": 1,
    "handle": "@example.creator",
    "display_name": "Example Creator",
    "login_email": "creator@example.com",
    "niche": "Healthy Food & Nutrition",
    "platform": "social",
    "bio": "Creator bio",
    "avatar_url": null,
    "follower_count": 25000,
    "engagement_rate": 0.05,
    "is_demo_creator": true,
    "created_at": "2026-01-01T12:00:00"
  }
]
```

### `POST /api/sim/auth/login`

Request:

```json
{"username": "demo.viewer", "password": "demo123"}
```

Response:

```json
{
  "access_token": "generated-demo-token",
  "username": "demo.viewer",
  "display_name": "Demo Viewer",
  "role": "demo_user"
}
```

### `POST /api/sim/auth/register`

Request:

```json
{"username": "demo.viewer", "password": "demo123", "email": "viewer@example.com"}
```

Response: same shape as `POST /api/sim/auth/login`.

```json
{
  "access_token": "generated-demo-token",
  "username": "demo.viewer",
  "display_name": "Demo Viewer",
  "role": "demo_user"
}
```

### `GET /api/sim/creators/{handle}`

Request: `GET /api/sim/creators/example.creator`

Response:

```json
{
  "id": 1,
  "handle": "@example.creator",
  "display_name": "Example Creator",
  "login_email": "creator@example.com",
  "niche": "Healthy Food & Nutrition",
  "platform": "social",
  "bio": "Creator bio",
  "avatar_url": null,
  "follower_count": 25000,
  "engagement_rate": 0.05,
  "is_demo_creator": true,
  "created_at": "2026-01-01T12:00:00",
  "contents": [
    {
      "id": 1,
      "creator_id": 1,
      "content_slug": "example-post",
      "media_type": "post",
      "category": "Healthy Food & Nutrition",
      "thumbnail_path": "/static/media/thumbnails/example.jpg",
      "video_path": null,
      "caption": "Example post",
      "views": 1200,
      "likes": 80,
      "comments_count": 1,
      "posted_at": "2026-01-01T12:00:00",
      "comments": [
        {
          "id": 1,
          "content_id": 1,
          "author_handle": "@audience.member",
          "text": "Where can I get this?",
          "intent_label": "purchase_intent",
          "created_at": "2026-01-01T12:05:00"
        }
      ]
    }
  ]
}
```

### `GET /api/sim/feed`

Optional query parameters: `demo_only` (default `true`), `niche`, `media_type`,
`limit`.

Request: `GET /api/sim/feed?demo_only=false&limit=1`

Response:

```json
[
  {
    "id": 1,
    "creator_id": 1,
    "content_slug": "example-post",
    "media_type": "post",
    "category": "Healthy Food & Nutrition",
    "thumbnail_path": "/static/media/thumbnails/example.jpg",
    "video_path": null,
    "caption": "Example post",
    "views": 1200,
    "likes": 80,
    "comments_count": 1,
    "posted_at": "2026-01-01T12:00:00",
    "comments": [
      {
        "id": 1,
        "content_id": 1,
        "author_handle": "@audience.member",
        "text": "Where can I get this?",
        "intent_label": "purchase_intent",
        "created_at": "2026-01-01T12:05:00"
      }
    ],
    "creator": {
      "handle": "@example.creator",
      "display_name": "Example Creator",
      "niche": "Healthy Food & Nutrition",
      "avatar_url": null,
      "is_demo_creator": true
    }
  }
]
```

### `GET /api/sim/stats`

Request: `GET /api/sim/stats`

Response:

```json
{"demo_creators": 5, "total_creators": 45, "total_contents": 45, "total_comments": 120}
```

## Enterprise (`/api/enterprise`)

### `GET /api/enterprise/enterprises`

Request: `GET /api/enterprise/enterprises`

Response:

```json
[
  {
    "id": 1,
    "company_name": "Example Foods",
    "industry": "Food & Beverage",
    "target_categories": "Healthy Food & Nutrition",
    "monthly_budget": 50000,
    "contact_email": "team@example.com",
    "created_at": "2026-01-01T12:00:00"
  }
]
```

### `POST /api/enterprise/enterprises`

Request:

```json
{
  "company_name": "Example Foods",
  "industry": "Food & Beverage",
  "target_categories": "Healthy Food & Nutrition",
  "monthly_budget": 50000,
  "contact_email": "team@example.com"
}
```

Response:

```json
{
  "id": 1,
  "company_name": "Example Foods",
  "industry": "Food & Beverage",
  "target_categories": "Healthy Food & Nutrition",
  "monthly_budget": 50000,
  "contact_email": "team@example.com"
}
```

### `GET /api/enterprise/promotions`

Optional query parameters: `enterprise_id`, `category`.

Request: `GET /api/enterprise/promotions?enterprise_id=1`

Response:

```json
[
  {
    "id": 1,
    "enterprise_id": 1,
    "title": "Launch campaign",
    "product_name": "Millet Bowl",
    "category": "Healthy Food & Nutrition",
    "compensation_model": "hybrid",
    "flat_fee": 2500,
    "commission_pct": 10,
    "min_demand_score": 0,
    "status": "active",
    "created_at": "2026-01-01T12:00:00"
  }
]
```

### `POST /api/enterprise/promotions`

Request:

```json
{
  "enterprise_id": 1,
  "title": "Launch campaign",
  "product_name": "Millet Bowl",
  "category": "Healthy Food & Nutrition",
  "compensation_model": "hybrid",
  "flat_fee": 2500,
  "commission_pct": 10,
  "min_demand_score": 0,
  "status": "active"
}
```

Response:

```json
{
  "id": 1,
  "enterprise_id": 1,
  "title": "Launch campaign",
  "product_name": "Millet Bowl",
  "category": "Healthy Food & Nutrition",
  "compensation_model": "hybrid",
  "flat_fee": 2500,
  "commission_pct": 10,
  "min_demand_score": 0,
  "status": "active"
}
```

### `GET /api/enterprise/creators`

Optional query parameters: `niche`, `min_demand_score`, `available_only`,
`promotion_status`, `sort_by`, `limit`.

Request: `GET /api/enterprise/creators?niche=food&available_only=true&limit=1`

Response:

```json
[
  {
    "id": 1,
    "sim_creator_id": 1,
    "creator_handle": "@example.creator",
    "creator_name": "Example Creator",
    "niche": "Healthy Food & Nutrition",
    "followers": 25000,
    "engagement_rate": 0.05,
    "total_comments_tracked": 12,
    "high_intent_comments": 4,
    "audience_demand_score": 72.5,
    "promotion_fit_score": 78.0,
    "recommended_fee": 625.0,
    "available_for_promo": true,
    "promotion_status": "available",
    "enterprise_id": null,
    "promotion_id": null,
    "updated_at": "2026-01-01T12:00:00"
  }
]
```

### `POST /api/enterprise/creators/{sim_creator_id}/assign-promotion`

Request:

```json
{
  "enterprise_id": 1,
  "promotion_id": 1,
  "agreed_fee": 3000,
  "promotion_status": "assigned"
}
```

Response:

```json
{
  "message": "Creator promotion updated",
  "listing": {
    "id": 1,
    "sim_creator_id": 1,
    "creator_handle": "@example.creator",
    "creator_name": "Example Creator",
    "niche": "Healthy Food & Nutrition",
    "followers": 25000,
    "engagement_rate": 0.05,
    "total_comments_tracked": 12,
    "high_intent_comments": 4,
    "audience_demand_score": 72.5,
    "promotion_fit_score": 78.0,
    "recommended_fee": 3000,
    "available_for_promo": false,
    "promotion_status": "assigned",
    "enterprise_id": 1,
    "promotion_id": 1,
    "updated_at": "2026-01-01T12:00:00"
  }
}
```

## Internal (`/api/internal`)

### `POST /api/internal/comments/sync`

Request: `POST /api/internal/comments/sync` (no body)

Response:

```json
{"synced_comments": 120, "creator_snapshots_updated": 40, "category_snapshots_updated": 5}
```

### `POST /api/internal/creators/recompute-scores`

Request: `POST /api/internal/creators/recompute-scores` (no body)

Response:

```json
{"creators_updated": 40}
```

## Creator offers (`/api/creator`)

### `POST /api/creator/{sim_creator_id}/respond`

Accept or decline the pending offer assigned to the creator. A repeated matching
response is idempotent; attempting to reverse a completed response returns 409.

Request:

```json
{"response": "accept"}
```

Response:

```json
{
  "sim_creator_id": 1,
  "promotion_id": 1,
  "promotion_status": "accepted",
  "available_for_promo": false
}
```

The endpoint writes a `promotion_accepted` or `promotion_declined` event to the
simulation activity log.

## Matching (`/api/match`)

Factor scores are in the 0–100 range. The weighted contributions sum to
`match_score`; evidence confidence is returned separately and is not included in
that score. `embedding_engine` reports either `sentence-transformers` or the
logged `tfidf_cosine` fallback.

### `POST /api/match`

Request:

```json
{
  "product_name": "Millet Bowl",
  "category": "Healthy Food & Nutrition",
  "description": "A convenient, nourishing meal for busy students.",
  "budget": 2500,
  "objective": "max_reach",
  "top_k": 10
}
```

`objective` is one of `max_reach`, `min_cost_per_click`, or `max_engagement`.
`top_k` defaults to 10 and is limited to 1–100.

Response (one result shown):

```json
{
  "objective": "max_reach",
  "weights": {
    "audience_relevance": 0.78,
    "creator_product_compatibility": 0.07,
    "deal_quality": 0.03,
    "historical_performance": 0.1,
    "budget_compatibility": 0.02
  },
  "embedding_engine": "tfidf_cosine",
  "results": [
    {
      "sim_creator_id": 1,
      "creator_handle": "@seed.food01",
      "creator_name": "Food Creator 01",
      "niche": "Healthy Food & Nutrition",
      "followers": 1000000,
      "engagement_rate": 0.05,
      "recommended_fee": 25000,
      "match_score": 88,
      "breakdown": [
        {
          "factor": "audience_relevance",
          "score": 100,
          "weight": 0.78,
          "contribution": 78
        },
        {
          "factor": "creator_product_compatibility",
          "score": 50,
          "weight": 0.07,
          "contribution": 3.5
        },
        {
          "factor": "deal_quality",
          "score": 50,
          "weight": 0.03,
          "contribution": 1.5
        },
        {
          "factor": "historical_performance",
          "score": 50,
          "weight": 0.1,
          "contribution": 5
        },
        {
          "factor": "budget_compatibility",
          "score": 0,
          "weight": 0.02,
          "contribution": 0
        }
      ],
      "explanation": "Ranked for max reach: strongest weighted support came from audience relevance and historical performance. Category fit is 100/100; estimated fee is 25000 against a budget of 2500.",
      "missing_evidence": [
        "The creator biography is missing."
      ],
      "evidence": {
        "data_source": "CreatorPromotionListing + SimCreator + SimContent + SimComment",
        "last_updated": "2026-01-01T12:00:00",
        "missing_fields": ["creator_bio"],
        "anomaly_flags": [],
        "evidence_confidence": "medium"
      },
      "rank": 1
    }
  ]
}
```

### `POST /api/match/whatif`

Send the same match fields plus the objective being compared and the changed
objective. An optional `weights` object can override the new objective's weights;
it must contain the five known factors and sum to 1.

Request:

```json
{
  "product_name": "Millet Bowl",
  "category": "Healthy Food & Nutrition",
  "description": "A convenient, nourishing meal for busy students.",
  "budget": 2500,
  "comparison_objective": "max_reach",
  "objective": "min_cost_per_click",
  "top_k": 10
}
```

Response:

```json
{
  "comparison_objective": "max_reach",
  "objective": "min_cost_per_click",
  "weights": {
    "audience_relevance": 0.03,
    "creator_product_compatibility": 0.03,
    "deal_quality": 0.02,
    "historical_performance": 0.02,
    "budget_compatibility": 0.9
  },
  "embedding_engine": "tfidf_cosine",
  "old_top_creator_id": 1,
  "new_top_creator_id": 2,
  "results": [
    {
      "sim_creator_id": 2,
      "creator_handle": "@seed.food02",
      "creator_name": "Food Creator 02",
      "niche": "Healthy Food & Nutrition",
      "followers": 2500,
      "engagement_rate": 0.05,
      "recommended_fee": 50,
      "match_score": 93.95,
      "rank": 1,
      "breakdown": [
        {
          "factor": "audience_relevance",
          "score": 75,
          "weight": 0.03,
          "contribution": 2.25
        },
        {
          "factor": "creator_product_compatibility",
          "score": 50,
          "weight": 0.03,
          "contribution": 1.5
        },
        {
          "factor": "deal_quality",
          "score": 50,
          "weight": 0.02,
          "contribution": 1
        },
        {
          "factor": "historical_performance",
          "score": 50,
          "weight": 0.02,
          "contribution": 1
        },
        {
          "factor": "budget_compatibility",
          "score": 98,
          "weight": 0.9,
          "contribution": 88.2
        }
      ],
      "explanation": "Ranked for min cost per click: strongest weighted support came from budget compatibility and audience relevance.",
      "missing_evidence": [],
      "evidence": {
        "data_source": "CreatorPromotionListing + SimCreator + SimContent + SimComment",
        "last_updated": "2026-01-01T12:00:00",
        "missing_fields": [],
        "anomaly_flags": [],
        "evidence_confidence": "high"
      }
    }
  ],
  "changes": [
    {
      "sim_creator_id": 2,
      "old_rank": 2,
      "new_rank": 1,
      "rank_delta": 1,
      "factor_changes": {
        "audience_relevance": {
          "score_delta": 0,
          "contribution_delta": -56.25
        },
        "creator_product_compatibility": {
          "score_delta": 0,
          "contribution_delta": -2
        },
        "deal_quality": {
          "score_delta": 0,
          "contribution_delta": -0.5
        },
        "historical_performance": {
          "score_delta": 0,
          "contribution_delta": -4
        },
        "budget_compatibility": {
          "score_delta": 0,
          "contribution_delta": 86.24
        }
      }
    }
  ]
}
```

### `POST /api/match/feedback`

Request:

```json
{
  "enterprise_id": 1,
  "sim_creator_id": 2,
  "product_name": "Millet Bowl",
  "decision": "accept",
  "reason": "Strong category fit and affordable fee."
}
```

`decision` must be `accept` or `reject`; `reason` must contain non-whitespace
text.

Response:

```json
{
  "id": 1,
  "enterprise_id": 1,
  "sim_creator_id": 2,
  "product_name": "Millet Bowl",
  "decision": "accept",
  "reason": "Strong category fit and affordable fee.",
  "created_at": "2026-01-01T12:00:00"
}
```

### `GET /api/match/feedback/summary`

Returns platform-wide decision counts for the Admin Matchmaker overview.

Request: `GET /api/match/feedback/summary`

Response:

```json
{"accepted": 3, "rejected": 1, "total": 4}
```

### `GET /api/match/baseline`

Ranks available listings using category relevance only; ties are stable by
creator ID. This is the comparison baseline for evaluation.

Request: `GET /api/match/baseline?category=Healthy%20Food%20%26%20Nutrition&top_k=10`

Response:

```json
{
  "category": "Healthy Food & Nutrition",
  "results": [
    {
      "sim_creator_id": 1,
      "creator_handle": "@seed.food01",
      "creator_name": "Food Creator 01",
      "niche": "Healthy Food & Nutrition",
      "category_score": 100,
      "category_relevant": true,
      "rank": 1
    }
  ]
}
```
