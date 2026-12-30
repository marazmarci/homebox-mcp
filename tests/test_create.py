"""create_item: `location` resolves like move_item's destination (#18)."""
from __future__ import annotations

import json

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError
from test_move import _inventory


def _create_routes(router):
    """POST /entities -> new id 'new'; PUT, ensure-asset-ids and the final
    GET of the new item. Returns (post route, put route)."""
    post = router.post("/entities").mock(
        return_value=httpx.Response(200, json={"id": "new"}))
    put = router.put("/entities/new").mock(return_value=httpx.Response(200, json={}))
    router.post("/actions/ensure-asset-ids").mock(return_value=httpx.Response(200, json={}))
    router.get("/entities/new").mock(return_value=httpx.Response(
        200, json={"id": "new", "name": "Lens", "assetId": "000-099", "fields": []}))
    return post, put


def _parents(post, put):
    return (json.loads(post.calls.last.request.content).get("parentId"),
            json.loads(put.calls.last.request.content).get("parentId"))


def test_create_into_item_by_name(router, good_status):
    _inventory(router, {"bag": ("Camera Bag", ["Office", "Camera Bag"])})
    post, put = _create_routes(router)
    import homebox_mcp as hb
    assert hb.create_item("Lens", location="Camera Bag")["id"] == "new"
    assert _parents(post, put) == ("bag", "bag")


def test_create_into_item_by_path(router, good_status):
    _inventory(router, {
        "bag1": ("Camera Bag", ["Office", "Camera Bag"]),
        "bag2": ("Camera Bag", ["Car", "Camera Bag"]),
    })
    post, put = _create_routes(router)
    import homebox_mcp as hb
    hb.create_item("Lens", location="Car/Camera Bag")
    assert _parents(post, put) == ("bag2", "bag2")


def test_create_into_item_by_asset_id(router, good_status):
    _inventory(router, {
        "bag1": ("Camera Bag", ["Office", "Camera Bag"]),
        "bag2": ("Camera Bag", ["Car", "Camera Bag"]),
    })
    post, put = _create_routes(router)
    import homebox_mcp as hb
    hb.create_item("Lens", location="000-002")
    assert _parents(post, put) == ("bag2", "bag2")


def test_create_location_wins_over_same_named_item(router, good_status):
    _inventory(router, {"desk": ("Office", ["Car", "Office"])})
    post, put = _create_routes(router)
    import homebox_mcp as hb
    hb.create_item("Lens", location="Office")
    assert _parents(post, put) == ("o1", "o1")


def test_create_into_ambiguous_item_refused(router, good_status):
    _inventory(router, {
        "bag1": ("Camera Bag", ["Office", "Camera Bag"]),
        "bag2": ("Camera Bag", ["Car", "Camera Bag"]),
    })
    post, _ = _create_routes(router)
    import homebox_mcp as hb
    result = hb.create_item("Lens", location="Camera Bag")
    assert "ambiguous — 2 items match" in result["error"]
    assert not post.called


def test_create_unknown_location_refused(router, good_status):
    _inventory(router, {})
    post, _ = _create_routes(router)
    import homebox_mcp as hb
    result = hb.create_item("Lens", location="Nowhere")
    assert "no location or item named 'Nowhere'" in result["error"]
    assert not post.called


def test_create_without_location_has_no_parent(router, good_status):
    post, put = _create_routes(router)
    import homebox_mcp as hb
    hb.create_item("Lens")
    assert _parents(post, put) == (None, None)


# -- a create that can't be completed leaves nothing behind -----------------
def _reject_put(box, entity_status=500):
    """Make the fake answer every entity PUT with an error."""
    plain = box._dispatch

    def dispatch(request):
        if request.method == "PUT":
            box.calls.append(("PUT", request.url.path.removeprefix("/api/v1")))
            return httpx.Response(entity_status, json={"error": "Unknown Error"})
        return plain(request)
    box.router.routes[0].mock(side_effect=dispatch)


def test_create_removes_the_item_when_a_value_is_rejected(box):
    import homebox_mcp as hb
    _reject_put(box)
    with pytest.raises(ToolError, match="Homebox API error 500 on PUT"):
        hb.create_item("Lens", purchase_date="bad-date")
    assert box.entities == {}


def test_create_location_removes_the_location_when_a_value_is_rejected(box):
    import homebox_mcp as hb
    _reject_put(box, 422)
    with pytest.raises(ToolError, match="Homebox API error 422 on PUT"):
        hb.create_location("Shelf", description="x" * 1001)
    assert box.entities == {}


def test_create_reports_the_id_when_the_cleanup_fails_too(box):
    import homebox_mcp as hb
    plain = box._dispatch

    def dispatch(request):
        if request.method in ("PUT", "DELETE"):
            return httpx.Response(500, json={"error": "Unknown Error"})
        return plain(request)
    box.router.routes[0].mock(side_effect=dispatch)
    with pytest.raises(ToolError) as err:
        hb.create_item("Lens", purchase_date="bad-date")
    (left,) = box.entities
    assert left in str(err.value)
    assert "could not be removed again" in str(err.value)
    assert "500" in str(err.value)


def test_create_with_unknown_tag_refused(box):
    import homebox_mcp as hb
    box.add_tag("Optics")
    out = hb.create_item("Lens", tags=["optics", "no-such-tag"])
    assert "unknown tag(s) ['no-such-tag']" in out["error"]
    assert box.entities == {}


def test_create_with_known_tags(box):
    import homebox_mcp as hb
    box.add_tag("Optics")
    out = hb.create_item("Lens", tags=["optics"])
    assert [t["name"] for t in box.entities[out["id"]]["tags"]] == ["Optics"]
