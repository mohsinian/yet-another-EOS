"""App factory and the module-level ASGI app for `uvicorn app.main:app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.clock import Clock, FixedClock, load_anchored_clock
from app.config import Settings, get_settings
from app.db import make_engine, make_sessionmaker
from app.errors import register_error_handlers
from app.realtime.broker import Broker


def create_app(settings: Settings | None = None, *, clock: Clock | None = None) -> FastAPI:
    """Build the app. `settings` defaults to the environment; `clock` overrides the app clock."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings if settings is not None else get_settings()
        engine = make_engine(app.state.settings.database_url)
        app.state.engine = engine
        app.state.sessionmaker = make_sessionmaker(engine)
        if clock is not None:
            app.state.clock = clock
        elif app.state.settings.app_clock == "fixed":
            app.state.clock = FixedClock(app.state.settings.app_now)
        else:
            app.state.clock = await load_anchored_clock(engine, app.state.settings.app_now)
        app.state.broker = Broker(
            app.state.settings.database_url, app.state.sessionmaker, app.state.clock
        )
        await app.state.broker.start()
        yield
        await app.state.broker.stop()  # before the engine goes away
        await engine.dispose()

    app = FastAPI(
        title="yet-another-EOS API",
        version="0.1.0",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
