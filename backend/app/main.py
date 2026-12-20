from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import ci, github, health, issues, pull_requests, repos
from app.core.config import settings
from app.services.github.client import GitHubClient
from app.services.llm.client import LLMClient


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    client = GitHubClient(token=settings.github_token)
    app.state.github = client
    app.state.llm = LLMClient(settings)
    try:
        yield
    finally:
        await app.state.llm.aclose()
        await client.aclose()


app = FastAPI(title="Devora API", version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
app.include_router(github.router)
app.include_router(repos.router)
app.include_router(issues.router)
app.include_router(pull_requests.router)
app.include_router(ci.router)
