from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from ai_engine.api.routes import router

app = FastAPI(
    title="DealSense AI – Intelligent Influencer Recommendation and Campaign Analysis Engine",
    description="Product-First Influencer Recommendation Engine with Match Autopsy, Trust Radar, and Campaign Intelligence",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
