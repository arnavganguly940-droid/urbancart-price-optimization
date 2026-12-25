"""Builds the SKU recommendations from data/Cleaned_Dataset.xlsx,
or from the five raw Excel files if that is not there.
Same logic as the notebook. Run: python backend/pipeline.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

ROOT = Path(__file__).resolve().parent.parent
DATA, RESULTS = ROOT / "data", ROOT / "results"
HORIZON_WEEKS = 13


def fix_date(val):
    # text cells are DD-MM-YYYY; Excel-converted cells have day and month swapped
    if isinstance(val, str):
        return pd.to_datetime(val, dayfirst=True)
    if hasattr(val, "year"):
        return pd.Timestamp(year=val.year, month=val.day, day=val.month)
    return pd.NaT


def wavg(values, weights):
    return np.average(values, weights=weights) if weights.sum() > 0 else values.mean()


def load_cleaned(path):
    panel = pd.read_excel(path, sheet_name="Weekly Panel").rename(columns={
        "SKUID": "SKU_ID", "Product Name": "Product_Name", "Week Start Date": "Week_Start_Date",
        "Quantity Sold": "Quantity_Sold", "Avg Effective Price(INR)": "Price", "On Promo": "On_Promo",
        "Avg Competitor Price INR": "Competitor_Price_INR", "Base Cost(INR)": "Base_Cost_INR",
    })
    panel["Week_Start_Date"] = pd.to_datetime(panel["Week_Start_Date"])
    panel["Month"] = panel["Week_Start_Date"].dt.month
    return panel


def build_panel():
    cleaned = DATA / "Cleaned_Dataset.xlsx"
    if cleaned.exists():
        return load_cleaned(cleaned)
    tx = pd.read_excel(DATA / "transactions.xlsx")
    cp = pd.read_excel(DATA / "competitor_prices.xlsx")
    pm = pd.read_excel(DATA / "product_master.xlsx")
    promo = pd.read_excel(DATA / "promo_calendar.xlsx").iloc[:, :4]
    promo.columns = ["name", "start", "end", "discount"]

    tx["On_Promo"] = 0
    for row in promo.itertuples():
        tx.loc[tx["Date"].between(fix_date(row.start), fix_date(row.end)), "On_Promo"] = 1
    tx["Week_Start_Date"] = tx["Date"] - pd.to_timedelta(tx["Date"].dt.weekday, unit="D")

    keys = ["SKU_ID", "Category", "Week_Start_Date"]
    panel = pd.DataFrame([
        {**dict(zip(keys, key)),
         "Quantity_Sold": g["Quantity_Sold"].sum(),
         "Price": wavg(g["Effective_Price_INR"], g["Quantity_Sold"]),
         "On_Promo": g["On_Promo"].max()}
        for key, g in tx.groupby(keys)
    ])

    comp = cp.groupby(["SKU_ID", "Week_Start_Date"], as_index=False)["Competitor_Price_INR"].mean()
    panel = panel.merge(comp, on=["SKU_ID", "Week_Start_Date"], how="left")
    panel = panel.merge(pm[["SKU_ID", "Product_Name", "Base_Cost_INR"]], on="SKU_ID", how="left")
    panel = panel[panel["Week_Start_Date"] >= "2022-01-03"].reset_index(drop=True)
    panel["Month"] = panel["Week_Start_Date"].dt.month
    return panel


def fit(formula, data, **cov):
    return smf.ols(formula, data=data).fit(**cov)


def elasticities(panel):
    df = panel[panel["Quantity_Sold"] > 0].copy()
    df["log_qty"] = np.log(df["Quantity_Sold"])
    df["log_price"] = np.log(df["Price"])
    df["log_comp"] = np.log(df["Competitor_Price_INR"])
    base = "log_qty ~ log_price + log_comp + On_Promo + C(Month)"

    by_category = {}
    for cat, g in df.groupby("Category"):
        formula = base + (" + C(SKU_ID)" if g["SKU_ID"].nunique() > 1 else "")
        model = fit(formula, g, cov_type="cluster", cov_kwds={"groups": g["SKU_ID"]})
        by_category[cat] = model.params["log_price"]

    by_sku = {}
    for sku, g in df.groupby("SKU_ID"):
        if g["log_price"].std() < 0.01 or len(g) < 20:
            continue
        model = fit(base, g, cov_type="HC1")
        if model.pvalues["log_price"] < 0.05:
            by_sku[sku] = model.params["log_price"]
    return by_category, by_sku


def recommend(panel):
    by_category, by_sku = elasticities(panel)
    s = panel.groupby("SKU_ID").agg(
        category=("Category", "first"), name=("Product_Name", "first"),
        cost=("Base_Cost_INR", "first"), price=("Price", "mean"),
        weekly_qty=("Quantity_Sold", "mean"), competitor_price=("Competitor_Price_INR", "mean"),
    ).reset_index().rename(columns={"SKU_ID": "sku_id"})
    s["elasticity"] = [by_sku.get(k, by_category[c]) for k, c in zip(s["sku_id"], s["category"])]
    s["elasticity_source"] = ["SKU" if k in by_sku else "Category" for k in s["sku_id"]]

    changes = []
    for r in s.itertuples():
        e = r.elasticity
        target = r.cost * e / (e + 1) if e < -1 else r.price * 1.10
        limit = min(0.06 / abs(e), 0.15)
        changes.append(np.clip(target / r.price - 1, -limit, limit))
    changes = np.array(changes)

    # scale all changes so total volume falls by at most 3%
    qty, e = s["weekly_qty"].to_numpy(), s["elasticity"].to_numpy()
    volume = lambda k: (qty * (1 + e * changes * k)).sum() / qty.sum() - 1
    lo, hi = 0.0, 1.0
    if volume(1.0) >= -0.03:
        lo = 1.0
    else:
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if volume(mid) < -0.03 else (mid, hi)
    s["change_pct"] = changes * lo * 100
    s["recommended_price"] = s["price"] * (1 + changes * lo)
    s["new_weekly_qty"] = qty * (1 + e * changes * lo)
    return s


def summarise(s):
    def totals(price, qty):
        revenue = (s[price] * s[qty]).sum() * HORIZON_WEEKS
        profit = ((s[price] - s["cost"]) * s[qty]).sum() * HORIZON_WEEKS
        return {"revenue": revenue, "profit": profit, "volume": s[qty].sum() * HORIZON_WEEKS,
                "margin_pct": profit / revenue * 100}
    return {"current": totals("price", "weekly_qty"),
            "recommended": totals("recommended_price", "new_weekly_qty")}


if __name__ == "__main__":
    table = recommend(build_panel())
    RESULTS.mkdir(exist_ok=True)
    table.to_csv(RESULTS / "recommendations.csv", index=False)
    summary = summarise(table)
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
