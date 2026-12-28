from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.models.schemas import AnalyzeRequest, AnalyzeResponse
from app.services.analyzer import analyze

router = APIRouter()


@router.get("/health", tags=["ops"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "loglens-ai"}


@router.post("/api/v1/analyze", response_model=AnalyzeResponse, tags=["analysis"])
async def analyze_logs(
    req: AnalyzeRequest, settings: Settings = Depends(get_settings)
) -> AnalyzeResponse:
    return await analyze(req, settings)
