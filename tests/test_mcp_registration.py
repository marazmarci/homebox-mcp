"""MCPServer smoke test: tools are registered with the right schemas + hints."""
from __future__ import annotations

import asyncio

import homebox_mcp as hb


def _tools_by_name():
    tools = asyncio.run(hb.mcp.list_tools())
    return tools, {t.name: t for t in tools}


def test_many_tools_registered():
    tools, _ = _tools_by_name()
    assert len(tools) > 25


def test_search_items_schema_properties():
    _, by_name = _tools_by_name()
    props = by_name["search_items"].input_schema.get("properties", {})
    assert set(props) == {"query", "tags", "limit", "location",
                          "include_archived"}


def test_delete_item_is_destructive():
    _, by_name = _tools_by_name()
    assert by_name["delete_item"].annotations.destructive_hint is True


def test_get_item_is_read_only():
    _, by_name = _tools_by_name()
    assert by_name["get_item"].annotations.read_only_hint is True


def test_lists_come_back_as_one_structured_result(box):
    """Without a list return type the SDK sends one text block per element and
    no structured content, so a client can't tell it is one list."""
    box.add_tag("Fragile", description="handle with care")
    box.add_tag("Bin")

    def call(tool, **args):
        return asyncio.run(hb.mcp.call_tool(tool, args)).structured_content

    assert call("list_tags") == {"result": ["Bin", "Fragile"]}
    detail = call("list_tags", detail=True)["result"]
    assert [t["name"] for t in detail] == ["Bin", "Fragile"]
    assert detail[1]["description"] == "handle with care"
