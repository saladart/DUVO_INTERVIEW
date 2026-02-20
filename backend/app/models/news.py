from pydantic import BaseModel, Field


class NewsItem(BaseModel):
    id: str = Field(..., description="Stable article id")
    news_title: str
    news_category: str
    news_body: str
    news_url: str
    publisher: str
    date_of_publish: str


class ScrapeNewsResponse(BaseModel):
    csv_file: str
    total_items: int
    items: list[NewsItem]
