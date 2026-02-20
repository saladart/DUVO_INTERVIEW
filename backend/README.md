# Backend

FastAPI backend with Claude SDK agentic execution.

## What it does
- Uses Claude via Anthropic SDK.
- Claude decides when to call the `scrape_news` tool.
- Tool scrapes only:
  - BBC News
  - Seznam Zpravy
- Tool returns structured fields:
  - `id`
  - `news_title`
  - `news_category`
  - `news_body`
  - `news_url`
  - `publisher`
  - `date_of_publish`
- Data is exported to `news_YYMMDD.csv` in `backend/app/data/`.

## Run
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export CLUDE_SDK_KEY="your_key_here"
uvicorn app.main:app --reload --port 8000
```

## API
- `GET /api/health`
- `POST /api/agent/run`
- `POST /api/tools/scrape-news?limit_per_source=5` (direct tool/debug route)

### Agent request example
```bash
curl -X POST "http://localhost:8000/api/agent/run" \
  -H "Content-Type: application/json" \
  -d '{
    "instructions": "Scrape latest news from BBC and Seznam Zpravy and save to CSV.",
    "limit_per_source": 3
  }'
```
