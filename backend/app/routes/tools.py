from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app.models.news import ScrapeNewsResponse
from app.services.news_scraper import DATA_DIR, scrape_and_export_news

router = APIRouter(prefix="/api/tools", tags=["tools"])


@router.post("/scrape-news", response_model=ScrapeNewsResponse)
def scrape_news(limit_per_source: int = Query(default=5, ge=1, le=20)) -> ScrapeNewsResponse:
    # TODO: Add sanity check that requiested amount of news was actually scraped
    return scrape_and_export_news(limit_per_source=limit_per_source)


@router.get("/artifacts/{filename}")
def download_artifact(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    artifact_path = (DATA_DIR / safe_name).resolve()

    if not artifact_path.exists() or not artifact_path.is_file():
        raise HTTPException(status_code=404, detail="Artifact not found.")

    if DATA_DIR.resolve() not in artifact_path.parents:
        raise HTTPException(status_code=400, detail="Invalid artifact path.")

    return FileResponse(path=artifact_path, filename=safe_name, media_type="text/csv")
