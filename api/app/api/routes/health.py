"""GET /api/health: liveness plus the app clock, after one round trip to the database."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.clock import get_clock
from app.db import get_session
from app.schemas.meta import ErrorBody, ErrorResponse, Health

router = APIRouter(tags=["meta"])

UNAVAILABLE = ErrorBody(code="unavailable", message="Database unreachable")


@router.get(
    "/health",
    operation_id="getHealth",
    summary="Liveness and the app clock",
    response_model=Health,
    responses={503: {"model": ErrorResponse, "description": "Database unreachable"}},
)
async def health(
    request: Request, session: Annotated[AsyncSession, Depends(get_session)]
) -> Health | JSONResponse:
    """Liveness and the app clock"""
    try:
        await session.execute(text("SELECT 1"))
    # SQLAlchemyError: the statement failed (constraints are not possible here, so the
    # connection or the server is gone). OSError: the connection could not even be opened.
    except (SQLAlchemyError, OSError):
        return JSONResponse(status_code=503, content=ErrorResponse(error=UNAVAILABLE).model_dump())
    return Health(status="ok", now=get_clock(request).now())
