from fastapi import APIRouter, HTTPException

from app.models.agent import AgentRunRequest, AgentRunResponse
from app.services.agent_runner import run_agentic_news_task

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/run", response_model=AgentRunResponse)
def run_agent(request: AgentRunRequest) -> AgentRunResponse:
    try:
        return run_agentic_news_task(
            instructions=request.instructions,
            limit_per_source=request.limit_per_source,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Agent execution failed: {exc}") from exc
