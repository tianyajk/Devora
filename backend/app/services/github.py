import httpx

from app.schemas.github import RepositorySummary


async def fetch_repository(owner: str, repo: str) -> RepositorySummary:
    url = f"https://api.github.com/repos/{owner}/{repo}"
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
        response = await client.get(url)
    response.raise_for_status()
    return RepositorySummary.model_validate_json(response.content)
