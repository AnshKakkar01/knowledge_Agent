"""
tools/web_tools.py — web_search and read_url implementations.
Uses Tavily if TAVILY_API_KEY is set, otherwise falls back to DuckDuckGo (no key needed).
"""

import os
import requests
from urllib.parse import urlparse

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; KnowledgeAgent/1.0)"
}

# ---------------------------------------------------------------------------
# web_search
# ---------------------------------------------------------------------------

def web_search(query: str, num_results: int = 5) -> list[dict]:
    """
    Search the web. Returns list of {"title": ..., "url": ..., "snippet": ...}.
    Prefers Tavily if key available, else DuckDuckGo.
    """
    if TAVILY_API_KEY:
        return _tavily_search(query, num_results)
    return _ddg_search(query, num_results)


def _tavily_search(query: str, num_results: int) -> list[dict]:
    url = "https://api.tavily.com/search"
    payload = {
        "api_key": TAVILY_API_KEY,
        "query": query,
        "max_results": num_results,
        "search_depth": "basic",
    }
    try:
        resp = requests.post(url, json=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        return [
            {"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
            for r in data.get("results", [])
        ]
    except Exception as e:
        return [{"title": "Error", "url": "", "snippet": f"Tavily search failed: {e}"}]


def _ddg_search(query: str, num_results: int) -> list[dict]:
    try:
        try:
            from ddgs import DDGS
        except ImportError:
            from duckduckgo_search import DDGS
        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=num_results):
                results.append({
                    "title":   r.get("title", ""),
                    "url":     r.get("href", ""),
                    "snippet": r.get("body", "")[:200],
                })
        return results
    except Exception as e:
        return [{"title": "Error", "url": "", "snippet": f"DuckDuckGo search failed: {e}"}]


# ---------------------------------------------------------------------------
# read_url
# ---------------------------------------------------------------------------

def read_url(url: str, max_chars: int = 4000) -> dict:
    """
    Fetch and extract main text content from a URL.
    Returns {"url": ..., "title": ..., "text": ..., "error": None} or {"error": ...}.
    """
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return {"error": f"Invalid URL scheme: {parsed.scheme}"}

        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        content_type = resp.headers.get("Content-Type", "")

        if "text/html" not in content_type and "text/plain" not in content_type:
            return {"error": f"Unsupported content type: {content_type}"}

        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.text, "lxml")

        # Remove boilerplate tags
        for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form"]):
            tag.decompose()

        title = soup.title.string.strip() if soup.title and soup.title.string else url

        # Try <article> or <main> first, fall back to <body>
        main = soup.find("article") or soup.find("main") or soup.body
        text = main.get_text(separator="\n", strip=True) if main else ""

        # Collapse blank lines
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        clean_text = "\n".join(lines)[:max_chars]

        return {"url": url, "title": title, "text": clean_text, "error": None}

    except requests.RequestException as e:
        return {"url": url, "title": "", "text": "", "error": f"Request failed: {e}"}
    except Exception as e:
        return {"url": url, "title": "", "text": "", "error": f"Parse error: {e}"}


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def format_search_results(results: list[dict]) -> str:
    if not results:
        return "No results found."
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. [{r['title']}]({r['url']})\n   {r['snippet']}")
    return "\n\n".join(lines)
