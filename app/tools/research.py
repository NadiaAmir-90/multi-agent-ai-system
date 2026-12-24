"""Tavily tools for the live niche and SEO research agents."""

import os

from dotenv import load_dotenv
from langchain.tools import tool
from tavily import TavilyClient

load_dotenv()
key = os.getenv("TAVILY_API_KEY")
if not key:
    raise ValueError("TAVILY_API_KEY is missing from environment variables.")
tavily = TavilyClient(api_key=key)


def _search(query: str) -> list[dict]:
    response = tavily.search(query=query, search_depth="advanced", max_results=3)
    return response.get("results", [])


@tool
def niche_search(query: str) -> str:
    """
    Search for relevant business niche and industry
    information using Tavily.
    """

    try:
        results = _search(query)

        if not results:
            return "No relevant search results were found."

        formatted_results = []

        for result in results:
            formatted_results.append(
                f"""
Title: {result.get("title", "N/A")}
URL: {result.get("url", "N/A")}
Content: {(result.get("content") or "N/A")[:1200]}
"""
            )

        return "\n".join(formatted_results)

    except Exception as e:
        return f"Tavily search failed: {str(e)}"


@tool
def seo_search(query: str) -> dict:
    """
    Search for SEO keywords, search intent, local SEO
    opportunities, customer questions, and content ideas.
    """

    return {
        "query": query,
        "results": [
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "content": (item.get("content") or "")[:1200],
            }
            for item in _search(query)
        ],
    }
