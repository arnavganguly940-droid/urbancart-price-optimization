# UrbanCart price optimization

Our Stratify 2.0 (Price Point) project. We estimate price elasticity for UrbanCart's products and suggest new prices, while keeping the total drop in units sold within 3%.

Team CA$H: Yatharth Joshi, Gopala Zanwar, Arnav Ganguly

## What we did

1. Cleaned the data. The promo calendar had day and month swapped in some dates.
2. Built a weekly panel for each SKU.
3. Ran log-log regressions to get elasticity, by category and by SKU.
4. Suggested a price for each SKU and scaled the changes to meet the volume limit.

## Results (13-week simulation)

| | Change |
|---|---|
| Gross margin | 16.0% to 17.8% (about 11% relative, above the 8-10% target) |
| Gross profit | +10.1% |
| Revenue | -0.9% |
| Units sold | -3.0% |

These are model estimates from past data, not results of a live price test.

## Running it

Copy `Cleaned_Dataset.xlsx` (or the five raw files, see `data/README.md`) into `data/`, then:

    pip install -r requirements.txt
    python backend/pipeline.py
    uvicorn app:app --app-dir backend

Open http://127.0.0.1:8000. API docs are at `/docs`.

## API

| Endpoint | Returns |
|---|---|
| `GET /api/summary` | current vs recommended totals |
| `GET /api/categories` | category names |
| `GET /api/skus?category=` | recommendations per SKU |
| `GET /api/skus/{sku_id}` | one SKU |
| `GET /api/simulate?sku_id=&change_pct=` | effect of a price change (-15 to 15) |

## Folders

- `notebooks/` full analysis with charts
- `backend/` pipeline and API
- `frontend/` dashboard (plain HTML, CSS, JS)
