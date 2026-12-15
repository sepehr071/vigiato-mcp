"""Editorial feed and game ratings from Vigiato."""

import html
import re
from typing import Annotated

from pydantic import Field

from .http import SITE, ApiError, fetch
from .registry import tool

REST = SITE + "/wp-json/wp/v2"
FIELDS = "id,title,link,date,excerpt,categories,tags"
Page = Annotated[int, Field(ge=1, le=500)]
Query = Annotated[str, Field(max_length=100, description="Persian or English search text, e.g. GTA.")]
Id = Annotated[int, Field(ge=1, le=2147483647)]


def clean(text):
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def post(row, section=None, tag=None):
    link = row["link"]
    if not link.startswith(SITE + "/"):
        raise ApiError("Unexpected article link from Vigiato.")
    tags = row.get("tags") or []
    if section and section not in (row.get("categories") or []):
        raise ApiError("Vigiato returned a different section.")
    if tag and tag not in tags:
        raise ApiError("Vigiato returned an article without the requested tag.")
    return {
        "id": row["id"],
        "title": clean(row["title"]["rendered"]),
        "published": row["date"],
        "url": link,
        "summary": clean(row.get("excerpt", {}).get("rendered", ""))[:300],
        "sections": row.get("categories"),
        "tags": [*tags[:7], tag] if tag and tag not in tags[:8] else tags[:8],
    }


def score(body):
    point = re.search(r'vigiatoPoint__inside--point">\s*([0-9]{1,3})\s*<', body)
    verdict = re.search(r'vigiatoPoint__inside--description">(.*?)</div>', body, re.S)
    values = {}
    if point and int(point[1]) <= 100:
        values["rating_5"] = int(point[1]) / 20
    if verdict:
        values["verdict"] = clean(verdict[1])[:500]
    return values


async def terms(kind, query, page, limit):
    rows = await fetch(
        f"{REST}/{kind}",
        {
            "search": query.strip() or None,
            "orderby": "count",
            "order": "desc",
            "_fields": "id,name,count",
            "page": page,
            "per_page": limit,
        },
    )
    return [{"id": x["id"], "name": clean(x["name"]), "posts": x["count"]} for x in rows[:limit]]


@tool("Browse Vigiato sections")
async def vgt_sections(query: Query = "", page: Page = 1, limit: Annotated[int, Field(ge=1, le=50)] = 20):
    """List editorial sections and IDs for filtering vgt_search by topic."""
    return {"sections": await terms("categories", query, page, limit)}


@tool("Find Vigiato tags")
async def vgt_tags(query: Query, page: Page = 1, limit: Annotated[int, Field(ge=1, le=20)] = 8):
    """Find Vigiato tag IDs by game, franchise or topic name."""
    if not query.strip():
        raise ApiError("Enter a topic or game name.")
    return {"tags": await terms("tags", query, page, limit)}


@tool("Search Vigiato articles")
async def vgt_search(
    query: Query = "",
    section_id: Annotated[
        int | None, Field(ge=1, le=2147483647, description="ID from vgt_sections, e.g. 645 for game guides.")
    ] = None,
    tag_id: Annotated[
        int | None, Field(ge=1, le=2147483647, description="ID from vgt_tags, e.g. 2750 for GTA.")
    ] = None,
    page: Page = 1,
    limit: Annotated[int, Field(ge=1, le=15)] = 6,
):
    """Find recent Vigiato articles by keyword, section or tag with IDs for vgt_article."""
    data = await fetch(
        f"{REST}/posts",
        {
            "search": query.strip() or None,
            "categories": section_id,
            "tags": tag_id,
            "page": page,
            "per_page": limit,
            "_fields": FIELDS,
        },
    )
    return {"articles": [post(x, section_id, tag_id) for x in data[:limit]]}


@tool("Game reviews and verdicts")
async def vgt_reviews(query: Query = "", page: Page = 1, limit: Annotated[int, Field(ge=1, le=6)] = 3):
    """List game reviews with editorial ratings out of five and verdicts where available."""
    data = await fetch(
        f"{REST}/posts",
        {
            "search": query.strip() or None,
            "categories": 4299,
            "page": page,
            "per_page": limit,
            "_fields": FIELDS + ",content",
        },
    )
    return {
        "reviews": [
            {**post(x, section=4299), **score(x["content"]["rendered"])}
            for x in data[:limit]
            if not x["content"].get("protected")
        ]
    }


@tool("Article excerpt and review score")
async def vgt_article(article_id: Id, max_chars: Annotated[int, Field(ge=100, le=3000)] = 900):
    """Read an article excerpt, publication details and optional game review score by post ID."""
    row = await fetch(f"{REST}/posts/{article_id}", {"_fields": FIELDS + ",content"})
    if not isinstance(row, dict) or row.get("id") != article_id:
        raise ApiError("Vigiato did not return this article. Check the ID with vgt_search.")
    content = row["content"]
    if content.get("protected"):
        raise ApiError("This article is restricted.")
    text = clean(content["rendered"])
    return {**post(row), **score(content["rendered"]), "excerpt": text[:max_chars], "truncated": len(text) > max_chars}
