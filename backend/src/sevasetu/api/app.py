"""FastAPI app.  uv run uvicorn sevasetu.api.app:app --port 8010   (OpenAPI docs at /docs)"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from sevasetu.db.base import make_session
from sevasetu.domain.application import IllegalTransition
from sevasetu.llm import LLM

from .routes import (admin, analytics, applications, consent, console, evals, gate, hours, opportunities, orgs,
                     postings, profiles, proof, tailor, tools)

from .routes import interviews  # noqa: E402


def create_app(url: str | None = None, llm: LLM | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine, sm = make_session(url)
        app.state.engine, app.state.sessionmaker = engine, sm
        app.state.llm = llm or LLM()
        yield
        engine.dispose()

    app = FastAPI(title="Opportunity marketplace API (working title)", version="0.1.0", lifespan=lifespan)
    # Local dev and demo frontends only (Vite on 5173-5199).
    app.add_middleware(CORSMiddleware, allow_origin_regex=r"http://(localhost|127\.0\.0\.1):51\d\d",
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(IllegalTransition)
    async def illegal(_: Request, e: IllegalTransition):
        return JSONResponse(status_code=409, content={"detail": {"error": "illegal_transition", "message": str(e)}})

    for r in (opportunities, profiles, consent, applications, postings, proof, tailor, tools, gate, console, evals,
              analytics):
        app.include_router(r.router)
    for r in (hours, orgs, admin):  # concept v3: proof, poster verification, review queue
        app.include_router(r.router)
    app.include_router(interviews.router)
    return app


app = create_app()
