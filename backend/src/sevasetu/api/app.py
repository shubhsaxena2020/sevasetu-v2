"""FastAPI app.  uv run uvicorn sevasetu.api.app:app --port 8010   (OpenAPI docs at /docs)"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from sevasetu.db.base import make_session
from sevasetu.domain.application import IllegalTransition
from sevasetu.llm import LLM

from .routes import applications, consent, console, gate, opportunities, postings, profiles, proof, tailor, tools


def create_app(url: str | None = None, llm: LLM | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine, sm = make_session(url)
        app.state.engine, app.state.sessionmaker = engine, sm
        app.state.llm = llm or LLM()
        yield
        engine.dispose()

    app = FastAPI(title="Opportunity marketplace API (working title)", version="0.1.0", lifespan=lifespan)
<<<<<<< HEAD
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173",
                                    "http://localhost:5174", "http://127.0.0.1:5174"],
=======
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:5175", "http://127.0.0.1:5175"],
>>>>>>> worktree-agent-a10eb5764f2c0d872
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(IllegalTransition)
    async def illegal(_: Request, e: IllegalTransition):
        return JSONResponse(status_code=409, content={"detail": {"error": "illegal_transition", "message": str(e)}})

    for r in (opportunities, profiles, consent, applications, postings, proof, tailor, tools, gate, console):
        app.include_router(r.router)
    return app


app = create_app()
