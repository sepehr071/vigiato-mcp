import pytest
from conftest import fixture

pytestmark = pytest.mark.anyio
base = "/wp-json/wp/v2/"


async def test_filters(client, api):
    api[base + "categories"] = fixture("sections")
    api[base + "tags"] = fixture("tags")
    api[base + "posts"] = fixture("tagged")
    sections = (await client.call_tool("vgt_sections", {})).structured_content["sections"]
    assert any(x["id"] == 4299 for x in sections)
    tag = (await client.call_tool("vgt_tags", {"query": "GTA"})).structured_content["tags"][0]
    assert tag["id"] == 2750
    data = (
        await client.call_tool("vgt_search", {"section_id": 4299, "tag_id": tag["id"], "page": 2, "limit": 1})
    ).structured_content
    assert data["articles"][0]["id"] == 232630
    query = api.calls[-1].url.params
    assert query["page"] == "2" and query["tags"] == "2750" and query["categories"] == "4299"


@pytest.mark.parametrize("filters", [{"tag_id": 2750}, {"section_id": 645}])
async def test_reject_substituted_filters(client, api, filters):
    api[base + "posts"] = fixture("posts")
    assert (await client.call_tool("vgt_search", filters)).is_error


async def test_selected_tag_after_eight_entries_is_retained(client, api):
    row = fixture("tagged")[0]
    row["tags"] = [*range(1, 10), 2750]
    api[base + "posts"] = [row]
    data = (await client.call_tool("vgt_search", {"tag_id": 2750})).structured_content
    tags = data["articles"][0]["tags"]
    assert 2750 in tags and len(tags) == 8


async def test_protected_review_is_omitted(client, api):
    row = fixture("review")
    row["content"]["protected"] = True
    api[base + "posts"] = [row]
    data = (await client.call_tool("vgt_reviews", {})).structured_content
    assert data["reviews"] == []


async def test_score(client, api):
    row = fixture("review")
    api[base + "posts"] = [row, {**row, "content": {"rendered": "unrated"}}]
    api[base + "posts/729751"] = row
    reviews = (await client.call_tool("vgt_reviews", {})).structured_content["reviews"]
    assert reviews[0]["rating_5"] == 4 and "rating_5" not in reviews[1]
    result = (await client.call_tool("vgt_article", {"article_id": 729751, "max_chars": 100})).structured_content
    assert "Warhammer" in result["title"] and len(result["excerpt"]) <= 100 and "<" not in result["excerpt"]


async def test_errors(client, api):
    assert (await client.call_tool("vgt_article", {"article_id": -2})).is_error
    assert (await client.call_tool("vgt_tags", {"query": " "})).is_error
    assert not api.calls
    api[base + "posts/1"] = {"id": 1, "content": {"protected": True}}
    assert (await client.call_tool("vgt_article", {"article_id": 1})).is_error
    api[base + "posts/3"] = fixture("review")
    assert (await client.call_tool("vgt_article", {"article_id": 3})).is_error
    api[base + "posts/2"] = {**fixture("review"), "id": 2, "content": {"rendered": "<SCRIPT>bad</SCRIPT><p>safe</p>"}}
    assert (await client.call_tool("vgt_article", {"article_id": 2})).structured_content["excerpt"] == "safe"
    api[base + "posts"] = []
    assert not (await client.call_tool("vgt_search", {"query": "zzzzzz"})).structured_content["articles"]
