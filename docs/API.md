# Existing API reference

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
