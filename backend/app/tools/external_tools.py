"""
app/tools/external_tools.py
----------------------------
Definitions of all "sensitive" tools that require human approval before
execution.  Each tool is a plain Python async function plus a matching
LangChain StructuredTool / Tool descriptor so the LLM knows about it.

HITL tools:
  • github_crawl_repo    – list files / README of a GitHub repo
  • github_search_repos  – search GitHub repos by query
  • linkedin_get_profile – fetch a LinkedIn public profile

Safe tools (no approval needed):
  • get_current_time     – trivial example of a safe tool
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx
from langchain_core.tools import tool

from app.core.config import settings


# ─────────────────────────────────────────────────────────────────────────────
# HITL tools  (all async; called by the background task runner)
# ─────────────────────────────────────────────────────────────────────────────

async def execute_github_crawl_repo(repo_url: str) -> dict[str, Any]:
    """
    Fetch the default-branch README and top-level file tree of a GitHub repo.
    Requires GITHUB_TOKEN in .env for higher rate limits (but works without).
    """
    # Parse owner/repo from URL or "owner/repo" shorthand
    if "github.com" in repo_url:
        parts = repo_url.rstrip("/").split("github.com/")[-1].split("/")
        owner, repo = parts[0], parts[1]
    else:
        owner, repo = repo_url.split("/")[:2]

    headers = {"Accept": "application/vnd.github+json"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    async with httpx.AsyncClient(timeout=15) as client:
        # Get repo metadata
        r = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}", headers=headers
        )
        r.raise_for_status()
        repo_data = r.json()

        # Get file tree (root)
        t = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/git/trees/HEAD",
            headers=headers,
            params={"recursive": "0"},
        )
        tree = t.json().get("tree", []) if t.status_code == 200 else []

        # Try README
        readme_content = ""
        try:
            rd = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/readme",
                headers={**headers, "Accept": "application/vnd.github.raw"},
            )
            if rd.status_code == 200:
                readme_content = rd.text[:3000]  # cap at 3k chars
        except Exception:
            pass

    return {
        "repo": f"{owner}/{repo}",
        "description": repo_data.get("description", ""),
        "stars": repo_data.get("stargazers_count", 0),
        "forks": repo_data.get("forks_count", 0),
        "language": repo_data.get("language", ""),
        "topics": repo_data.get("topics", []),
        "files": [f["path"] for f in tree if f["type"] == "blob"][:30],
        "readme_snippet": readme_content[:1500],
    }


async def execute_github_search_repos(query: str, max_results: int = 5) -> dict[str, Any]:
    """Search GitHub repositories by keyword."""
    headers = {"Accept": "application/vnd.github+json"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(
            "https://api.github.com/search/repositories",
            headers=headers,
            params={"q": query, "sort": "stars", "per_page": max_results},
        )
        r.raise_for_status()
        data = r.json()

    items = [
        {
            "full_name": i["full_name"],
            "description": i.get("description", ""),
            "stars": i["stargazers_count"],
            "url": i["html_url"],
            "language": i.get("language", ""),
        }
        for i in data.get("items", [])
    ]
    return {"query": query, "total_count": data.get("total_count", 0), "results": items}


async def execute_linkedin_get_profile(profile_url: str) -> dict[str, Any]:
    """
    Fetch a LinkedIn public profile.
    In production wire this to a real LinkedIn API / scraping service.
    Returns mock data when no API key is configured.
    """
    if not settings.linkedin_api_key:
        # Return informative mock data so demo still works without a key
        return {
            "note": "LinkedIn API key not configured – returning mock data.",
            "profile_url": profile_url,
            "name": "Jane Doe (mock)",
            "headline": "Senior Software Engineer at Acme Corp",
            "location": "San Francisco, CA",
            "connections": "500+",
            "experience": [
                {"title": "Senior SWE", "company": "Acme Corp", "duration": "2020-present"},
                {"title": "SWE", "company": "Beta Inc", "duration": "2017-2020"},
            ],
        }

    # # Real call – adapt to your chosen LinkedIn API provider
    # async with httpx.AsyncClient(timeout=20) as client:
    #     r = await client.get(
    #         "https://api.example-linkedin-provider.com/profile",
    #         headers={"X-API-KEY": settings.linkedin_api_key},
    #         params={"url": profile_url},
    #     )
    #     r.raise_for_status()
    #     return r.json()

    async with httpx.AsyncClient(timeout=120) as client:
        # Extract LinkedIn public identifier properly
        if profile_url.startswith("https://www.linkedin.com"):
            profile_id = (
                profile_url.rstrip("/")
                .split("/in/")[-1]
                .split("/")[0]
            )
        else:
            profile_id = profile_url.rstrip("/")

        r = await client.get(
            "https://api.scrapingdog.com/profile",
            params={
                "api_key": settings.linkedin_api_key,
                "id": profile_id,
                "type": "profile",
                "premium": "true",
                "webhook": "false",
                "fresh": "false",
            },
        )

        r.raise_for_status()

        # ScrapingDog returns a list
        data = r.json()

        if isinstance(data, list) and len(data) > 0:
            return data[0]

        return data
# ─────────────────────────────────────────────────────────────────────────────
# Safe tools  (executed immediately, no approval)
# ─────────────────────────────────────────────────────────────────────────────

@tool
def get_current_time() -> str:
    """Return the current UTC date and time."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


# ─────────────────────────────────────────────────────────────────────────────
# Registry – used by the graph to dispatch tool calls
# ─────────────────────────────────────────────────────────────────────────────

#: Tools that need human approval before running
HITL_TOOL_NAMES: set[str] = {
    "github_crawl_repo",
    "github_search_repos",
    "linkedin_get_profile",
}

#: Maps tool name → async executor function
TOOL_EXECUTORS: dict[str, Any] = {
    "github_crawl_repo": execute_github_crawl_repo,
    "github_search_repos": execute_github_search_repos,
    "linkedin_get_profile": execute_linkedin_get_profile,
}

# LangChain tool descriptors sent to the LLM so it knows what to call
LANGCHAIN_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "github_crawl_repo",
            "description": (
                "Crawl a GitHub repository: retrieve its README, file tree, "
                "stars, forks, language and topics. "
                "Use when the user wants to explore or analyse a specific GitHub repo."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "repo_url": {
                        "type": "string",
                        "description": "Full GitHub URL or 'owner/repo' shorthand.",
                    }
                },
                "required": ["repo_url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "github_search_repos",
            "description": (
                "Search GitHub for repositories matching a keyword query. "
                "Returns top results with star counts and descriptions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search keywords."},
                    "max_results": {
                        "type": "integer",
                        "description": "Max repos to return (default 5).",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "linkedin_get_profile",
            "description": (
                "Fetch a LinkedIn public profile given its URL. "
                "Returns name, headline, location, experience etc."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "profile_url": {
                        "type": "string",
                        "description": "Full LinkedIn profile URL.",
                    }
                },
                "required": ["profile_url"],
            },
        },
    },
]