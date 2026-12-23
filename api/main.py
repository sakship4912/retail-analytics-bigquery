"""An API that scores one first visit: how likely is a purchase within 30 days?"""

import json
import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from .scoring import features_from_visit, probability

MODEL_PATH = Path(os.environ.get("MODEL_PATH", Path(__file__).with_name("model.json")))

app = FastAPI(
    title="Return buyer API",
    description="Predicts whether a new visitor to the Google Merchandise Store "
    "comes back to buy within 30 days of their first visit.",
)
model = json.loads(MODEL_PATH.read_text()) if MODEL_PATH.exists() else None


class Visit(BaseModel):
    """What the visitor did on their first visit."""

    pageviews: int = Field(ge=0, le=10_000, examples=[14])
    seconds_on_site: int = Field(ge=0, le=86_400, examples=[620])
    product_views: int = Field(0, ge=0, le=10_000, examples=[4])
    add_to_carts: int = Field(0, ge=0, le=10_000, examples=[1])
    reached_checkout: bool = False
    bought: bool = Field(False, description="Did they already buy on this visit?")
    channel: str = Field(max_length=100, examples=["Organic Search"])
    device: Literal["desktop", "mobile", "tablet"] = "desktop"
    operating_system: str = Field("(not set)", max_length=100, examples=["Macintosh"])
    country: str = Field(max_length=100, examples=["United States"])


class Prediction(BaseModel):
    probability: float
    top_5_percent: bool = Field(
        description="True when the score would be in the top 5% of the visitors used for training. "
        "Few visitors return, so even these have only a small chance of buying."
    )


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")


@app.get("/health")
def health():
    return {"status": "ok", "model_loaded": model is not None}


@app.post("/predict")
def predict(visit: Visit) -> Prediction:
    if model is None:
        raise HTTPException(503, "No model yet. Run export_model.py first.")
    score = probability(model, features_from_visit(visit.model_dump(), model))
    return Prediction(probability=round(score, 6), top_5_percent=score >= model["threshold"])
