import os
import sys
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Ensure root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ai_engine.api.routes import router

app = FastAPI(
    title="DealSense AI – Intelligent Influencer Recommendation Engine",
    description="Product-First Influencer Recommendation Engine with Match Autopsy, Trust Radar, and Campaign Intelligence",
    version="2.0.0"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include all 6 production endpoints
app.include_router(router)
