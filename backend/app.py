import json
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "results" / "recommendations.csv"

app = FastAPI(title="UrbanCart Price Optimization API")


def load():
    if not TABLE.exists():
        raise HTTPException(503, "No results yet. Run: python backend/pipeline.py")
    return pd.read_csv(TABLE)


def find(sku_id):
    table = load()
    row = table[table["sku_id"] == sku_id]
    if row.empty:
        raise HTTPException(404, "SKU not found")
    return row.iloc[0].to_dict()


@app.get("/api/summary")
def summary():
    load()
    return json.loads((ROOT / "results" / "summary.json").read_text())


@app.get("/api/categories")
def categories():
    return sorted(load()["category"].unique().tolist())


@app.get("/api/skus")
def skus(category: str | None = None):
    table = load()
    if category:
        table = table[table["category"] == category]
    return table.to_dict(orient="records")


@app.get("/api/skus/{sku_id}")
def sku(sku_id: str):
    return find(sku_id)


@app.get("/api/simulate")
def simulate(sku_id: str, change_pct: float = Query(..., ge=-15, le=15)):
    r = find(sku_id)
    price = r["price"] * (1 + change_pct / 100)
    qty = r["weekly_qty"] * (1 + r["elasticity"] * change_pct / 100)
    return {"price": price, "weekly_qty": qty,
            "weekly_profit": (price - r["cost"]) * qty,
            "current_weekly_profit": (r["price"] - r["cost"]) * r["weekly_qty"]}


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
