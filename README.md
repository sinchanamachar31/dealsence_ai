# DealSense AI

DealSense AI is a creator-product matching platform with a FastAPI backend and
an existing Create React App frontend. It provides Enterprise Console, DealSense
Creator Hub, and Admin Matchmaker workspaces.

## Run locally

1. Copy `.env.example` to `.env` in the repository root. The example configures
   local SQLite databases; change the database URLs only if you intend to use
   another database.
2. From the repository root, install Python dependencies and start the API:

   ```powershell
   pip install -r requirements.txt
   uvicorn backend.main:app --reload
   ```

   Interactive API documentation is at
   [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).
3. In a separate terminal, install frontend dependencies and start the app:

   ```powershell
   cd frontend
   npm install
   npm start
   ```

   The frontend opens at [http://localhost:3000](http://localhost:3000).
   Set `REACT_APP_API_URL` before starting React to use a different backend;
   the default is `http://127.0.0.1:8000`.

The role picker is a demo-only session selector, not authentication. Choose an
enterprise or creator record from the API, or enter the Admin Matchmaker
workspace. The selected role is held in React state and guarded browser storage.

## Seed demo data

From the repository root, run:

```powershell
python -m backend.scripts.seed_demo
```

The repeatable seed creates three enterprises, five promotions, and 40 synthetic
creators across five niches, with posts and audience comments. It runs comment
sync and creator-score recomputation. Matching fixtures include a high-reach
creator, a low-fee creator, missing profile details, stale listings, and an
engagement spike. Re-running the seed restores these fixtures.

## Demo flow

1. Start the API and React app as above, then seed the demo database.
2. In Enterprise Console, create a promotion in `Healthy Food & Nutrition` (or
   use the seeded Millet Bowl promotion).
3. Open Admin Matchmaker → Match workbench. Select the enterprise and promotion,
   run `Maximize reach`, then switch the what-if objective to
   `Minimize cost per click`. With the seeded Millet Bowl promotion, the top
   creator changes from `@seed.food01` to `@seed.food02`; the Autopsy and Trust
   Radar explain score factors and evidence quality.
4. Assign a ranked creator to the promotion. In DealSense Creator Hub, select
   that creator, open Promotion offers, and accept the offer.
5. Return to Enterprise Console → My campaigns to see the accepted status.
6. Admin Overview has comment-sync and score-recompute tools. Re-running score
   recomputation refreshes stale timestamps and calculated fees; run the seed
   command again to restore the matching demonstration fixtures.

## Matching engine

The matcher uses one objective-weight configuration in
`backend/services/matching.py`. It combines category/reach relevance,
creator-product text compatibility, promotion fit, engagement history, and
budget compatibility. The returned evidence-confidence value is calculated
separately and never contributes to match score. Engagement anomalies are
reported with a z-score.

When `sentence-transformers` and its model are available, the matcher lazily
uses the `all-MiniLM-L6-v2` sentence embedding model (override with
`DEALSENSE_SENTENCE_MODEL`). If the package or model cannot be loaded, it logs
the condition and uses the in-repository TF-IDF cosine fallback. The current
verified environment does not have `sentence-transformers`, so its active
engine is `tfidf_cosine`.

## Validation

Run the backend unit tests:

```powershell
python -m unittest backend.tests.test_creator_routes backend.tests.test_matching
```

Run the React tests and production build from `frontend`:

```powershell
npm test -- --watchAll=false --runInBand
npm run build
```

See [docs/API.md](docs/API.md) for all backend routes and request/response
examples. Keep `.env`, secrets, and local database files out of version control.
