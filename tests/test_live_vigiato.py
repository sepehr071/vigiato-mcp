import pytest

pytestmark = [pytest.mark.live, pytest.mark.anyio]


async def test_catalog(client):
    async def get(tool, **args):
        r = await client.call_tool("vgt_" + tool, args)
        assert not r.is_error, r.content
        return r.structured_content

    assert (await get("sections"))["sections"]
    tag = (await get("tags", query="GTA"))["tags"][0]
    post = (await get("search", tag_id=tag["id"], limit=1))["articles"][0]
    assert tag["id"] in post["tags"]
    tagged = (await get("search", tag_id=tag["id"], section_id=4299, page=2, limit=1))["articles"][0]
    assert tag["id"] in tagged["tags"] and 4299 in tagged["sections"]
    assert (await get("article", article_id=post["id"]))["title"] == post["title"]
    assert (await get("reviews", limit=2))["reviews"]
    review = await get("article", article_id=729751)
    assert review["rating_5"] == 4 and review["verdict"]
