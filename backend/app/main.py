from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import github, health, repos
from app.clients.github import GitHubClient
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    client = GitHubClient(token=settings.github_token)
    app.state.github = client
    try:
        yield
    finally:
        await client.aclose()


app = FastAPI(title="DevFlow API", version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
app.include_router(github.router)
app.include_router(repos.router)
