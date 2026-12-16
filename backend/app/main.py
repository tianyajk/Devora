from fastapi import FastAPI

from app.api import github, health

app = FastAPI(title="DevFlow API", version="0.1.0")
app.include_router(health.router)
app.include_router(github.router)
