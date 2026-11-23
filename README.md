# DealSense AI

DealSense AI is a creator-product matching platform with a FastAPI backend and a
React frontend.

## Run locally

1. Copy `.env.example` to `.env` in the repository root. The example uses local
   SQLite databases; update the URLs there if needed.
2. From the repository root, install Python dependencies and start the API:

   ```powershell
   pip install -r requirements.txt
   uvicorn backend.main:app --reload
   ```

   API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).
3. In a separate terminal, install frontend dependencies and start React:

   ```powershell
   cd frontend
   npm install
   npm start
   ```

   The frontend opens at [http://localhost:3000](http://localhost:3000).

## Seed demo data

From the repository root, run:

```powershell
python -m backend.scripts.seed_demo
```

The script safely seeds 3 demo enterprises, 5 promotions, and 40 synthetic
creators across five niches with posts and comments. It then runs the same
comment-sync and creator-score recomputation logic as the internal API routes.
It can be run again without duplicating those demo records.

Keep `.env` and local database files out of version control.
