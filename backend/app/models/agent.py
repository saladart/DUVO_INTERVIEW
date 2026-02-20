from pydantic import BaseModel, Field

from app.models.news import ScrapeNewsResponse


class AgentRunRequest(BaseModel):
    instructions: str = Field(..., min_length=1)
    limit_per_source: int = Field(default=5, ge=1, le=20)


class AgentStep(BaseModel):
    type: str
    content: str


class AgentRunResponse(BaseModel):
    final_response: str
    steps: list[AgentStep]
    scrape_result: ScrapeNewsResponse | None = None
