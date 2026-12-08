import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import patch

if "fastmcp" not in sys.modules:
    try:
        import fastmcp  # noqa: F401
    except ModuleNotFoundError:
        class _FastMCP:
            def __init__(self, name):
                self.name = name

            def custom_route(self, *args, **kwargs):
                def deco(fn):
                    return fn
                return deco

            def tool(self, fn=None, **kwargs):
                if fn is None:
                    return lambda f: f
                return fn

        sys.modules["fastmcp"] = SimpleNamespace(FastMCP=_FastMCP)

from src.mcp_server import server as mcp_server
from src.mcp_server.payloads import as_str_list, bool_str, query_value_to_str, tag_operation_payload


def test_env_bool_and_transport_helpers():
    assert mcp_server._env_bool("MISSING_FLAG_XYZ", True) is True
    assert mcp_server._normalize_transport("") == "http"
    assert mcp_server._normalize_transport("default") == "http"
    assert mcp_server._normalize_transport("stdio") == "stdio"
    assert mcp_server._normalize_transport("sse") == "sse"
    assert mcp_server._normalize_transport("streamable-http") == "http"
    assert mcp_server._normalize_transport("other") == "other"
    assert as_str_list(None) == []
    assert as_str_list("a") == ["a"]
    assert bool_str(0) == "false"
    assert query_value_to_str(True) == "true"
    assert '"a"' in query_value_to_str({"a": 1})
    op = tag_operation_payload({"cn": "q", "query": "select 1", "timeout_ms": 5, "max_rows": 10})
    assert op["attributes"]["prsJsonConfigString"]["timeoutMs"] == 5


def _unwrap(obj):
    for attr in ("fn", "func", "__wrapped__"):
        inner = getattr(obj, attr, None)
        if callable(inner):
            return inner
    return obj


def test_mcp_tools_call_http_layer():
    captured = []

    async def fake_request(method, path, *, params=None, json_body=None):
        captured.append((method, path, params, json_body))
        if path.endswith("/objects/") and method == "GET":
            return {"ok": True, "data": {"data": [{"id": "obj-1"}]}}
        if path.endswith("/tags/") and method == "GET":
            return {"ok": True, "data": {"data": [{"id": "tag-1"}]}}
        return {"ok": True, "status": 200, "data": {"id": "n1"}}

    async def run():
        with patch.object(mcp_server, "_request", fake_request):
            health = await _unwrap(mcp_server.health)(None)
            assert health.body == b"OK"
            cfg = await _unwrap(mcp_server.config)(None)
            assert b"peresvet_base_url" in cfg.body
            await _unwrap(mcp_server.peresvet_openapi)()
            await _unwrap(mcp_server.peresvet_objects_list)(base="root", attributes=["cn"], filter={"cn": ["a"]})
            await _unwrap(mcp_server.peresvet_objects_tree)(base="root")
            await _unwrap(mcp_server.peresvet_object_create)(cn="pump", parent_id="p", description="d")
            child = await _unwrap(mcp_server.peresvet_object_get_child_id)(parent_id="p", cn="pump")
            assert child["data"]["id"] == "obj-1"
            await _unwrap(mcp_server.peresvet_tag_get_child_id)(parent_id="p", cn="tag")
            await _unwrap(mcp_server.peresvet_tags_list)(base="root")
            await _unwrap(mcp_server.peresvet_tag_create)(cn="t", parent_id="p")
            await _unwrap(mcp_server.peresvet_crud_read)(entity="objects", query={"id": ["a"]})
            await _unwrap(mcp_server.peresvet_crud_create)(entity="objects", payload={"attributes": {"cn": "x"}})
            await _unwrap(mcp_server.peresvet_crud_update)(entity="objects", payload={"id": "a"})
            await _unwrap(mcp_server.peresvet_crud_delete)(entity="objects", payload={"id": "a"})
            await _unwrap(mcp_server.peresvet_method_create)(cn="m", parent_id="p", method_address="pkg.fn")
            await _unwrap(mcp_server.peresvet_method_create)(
                cn="from-catalog",
                parent_id="p",
                method_address="placeholder",
                catalog_method_id="cat-1",
            )
            await _unwrap(mcp_server.peresvet_method_create)(
                cn="by-alert",
                parent_id="p",
                method_address="pkg.by_alert",
                initiated_by=["alert-1", "sched-1"],
                alert_events={"alert-1": ["alarm_off", "alarm_acked"]},
            )
            await _unwrap(mcp_server.peresvet_method_folder_create)(cn="stdlib", description="arith")
            await _unwrap(mcp_server.peresvet_method_folders_list)(base="root", scope=2, filter={"cn": ["stdlib"]})
            await _unwrap(mcp_server.peresvet_method_folder_update)(folder_id="f1", cn="renamed")
            await _unwrap(mcp_server.peresvet_method_folder_delete)(folder_id=["f1"])
            await _unwrap(mcp_server.peresvet_folder_create)(cn="Цех", parent_id="objects", description="группа")
            await _unwrap(mcp_server.peresvet_folders_list)(base="objects", scope=2, get_parent=True)
            await _unwrap(mcp_server.peresvet_folder_update)(folder_id="folder-1", cn="Участок", parent_id="obj-1")
            await _unwrap(mcp_server.peresvet_folder_delete)(folder_id="folder-1")
            await _unwrap(mcp_server.peresvet_method_description_import)(
                yaml_text="folders: []",
                parent_id="methods",
                probe=True,
            )
            await _unwrap(mcp_server.peresvet_virtual_method_create)(tag_id="t", method_address="pkg.fn")
            await _unwrap(mcp_server.peresvet_write_method_create)(tag_id="t", method_address="pkg.write")
            await _unwrap(mcp_server.peresvet_read_action_create)(tag_id="t", method_address="pkg.readact")
            await _unwrap(mcp_server.peresvet_write_action_create)(tag_id="t", method_address="pkg.writeact")
            await _unwrap(mcp_server.peresvet_object_copy)(source_id="s", parent_id="p")
            await _unwrap(mcp_server.peresvet_tag_copy)(source_id="s", parent_id="p")
            await _unwrap(mcp_server.peresvet_alert_copy)(source_id="s", parent_id="p")
            await _unwrap(mcp_server.peresvet_alert_create)(parent_id="t")
            await _unwrap(mcp_server.peresvet_alarms_get)(parent_id="o")
            await _unwrap(mcp_server.peresvet_alarms_get)(
                parent_id="o", fired=False, get_children=True, format_ts=True,
            )
            await _unwrap(mcp_server.peresvet_alarms_get)(
                alert_id="a1", start=1, finish=2, count=5, format_ts=True, fired=False,
            )
            await _unwrap(mcp_server.peresvet_alarm_ack)(alarm_id="a", x=1)
            await _unwrap(mcp_server.peresvet_alarm_ack)(alarm_id="a")
            await _unwrap(mcp_server.peresvet_schedule_create)(cn="s", start="2026-01-01T00:00:00")
            await _unwrap(mcp_server.peresvet_data_get)(query={"tagId": "t1"})
            await _unwrap(mcp_server.peresvet_data_set)(
                data=[{"tagId": "t1", "data": [[1733570000000000, 1.5, 0]]}],
            )
            await _unwrap(mcp_server.peresvet_connector_create)(cn="c")
            await _unwrap(mcp_server.peresvet_connector_update)(connector_id="c1")
            await _unwrap(mcp_server.peresvet_connector_copy)(source_id="c1")
            await _unwrap(mcp_server.peresvet_apply_hierarchy)(
                root_parent_id="p",
                tree=[{"cn": "obj", "tags": [{"cn": "t"}]}],
                link_to_default_storage=False,
            )
            await _unwrap(mcp_server.peresvet_connector_services)()
            await _unwrap(mcp_server.peresvet_connector_service_log_tail)(services=["methods_app"], limit=10)
            await _unwrap(mcp_server.peresvet_connector_service_log_clear)(services=["methods_app"])
            await _unwrap(mcp_server.peresvet_ptz)(tag_id="cam")
            await _unwrap(mcp_server.peresvet_ptz)(tag_id="cam", action="move", pan=1, tilt=0, zoom=0)

    asyncio.run(run())
    paths = [c[1] for c in captured]
    assert "/openapi.json" in paths
    assert "/v1/objects/" in paths
    assert "/v1/tags/copy" in paths
    catalog_calls = [
        item for item in captured
        if item[1].endswith("/methods/") and item[3] and item[3].get("catalogMethodId") == "cat-1"
    ]
    assert catalog_calls
    assert catalog_calls[0][3]["attributes"]["prsCatalogMethodId"] == "cat-1"
    assert catalog_calls[0][3]["attributes"]["prsMethodAddress"] == "placeholder"
    plain_method = next(
        item for item in captured
        if item[0] == "POST" and item[1] == "/v1/methods/" and item[3] and item[3].get("attributes", {}).get("cn") == "m"
    )
    assert "alertEvents" not in plain_method[3]
    by_alert = next(
        item for item in captured
        if item[0] == "POST" and item[1] == "/v1/methods/" and item[3] and item[3].get("attributes", {}).get("cn") == "by-alert"
    )
    assert by_alert[3]["initiatedBy"] == ["alert-1", "sched-1"]
    assert by_alert[3]["alertEvents"] == {"alert-1": ["alarm_off", "alarm_acked"]}
    folder_create = next(
        item for item in captured
        if item[1] == "/v1/methods/" and item[0] == "POST" and item[3] and item[3].get("folder") is True
    )
    assert folder_create[3]["attributes"]["cn"] == "stdlib"
    user_folder = next(item for item in captured if item[1] == "/v1/objects/" and item[0] == "POST" and item[3].get("folder") is True)
    assert "parentId" not in user_folder[3]
    assert user_folder[3]["attributes"]["cn"] == "Цех"
    user_folder_list = next(
        item for item in captured
        if item[1] == "/v1/objects/" and item[0] == "GET" and item[2] and ("base", "objects") in item[2]
    )
    user_folder_move = next(
        item for item in captured
        if item[1] == "/v1/objects/" and item[0] == "PUT" and item[3] and item[3].get("id") == "folder-1"
    )
    assert user_folder_move[3]["id"] == "folder-1"
    assert user_folder_move[3]["parentId"] == "obj-1"
    description = next(item for item in captured if item[1] == "/v1/methods/description")
    assert description[3] == {"yaml": "folders: []", "probe": True}
    assert "parentId" not in description[3]
    status = next(item for item in captured if item[1] == "/v1/ptz/" and item[0] == "GET")
    assert ("tagId", "cam") in status[2]
    move = next(item for item in captured if item[1] == "/v1/ptz/" and item[0] == "POST")
    assert move[3]["action"] == "move"
    assert move[3]["pan"] == 1
    method_codes = {
        item[3]["attributes"]["prsMethodAddress"]: item[3]["attributes"]["prsEntityTypeCode"]
        for item in captured
        if item[0] == "POST"
        and item[1] == "/v1/methods/"
        and item[3]
        and item[3].get("attributes", {}).get("prsMethodAddress") in {"pkg.write", "pkg.readact", "pkg.writeact"}
    }
    assert method_codes == {"pkg.write": 2, "pkg.readact": 3, "pkg.writeact": 4}
    assert all(item[3].get("initiatedBy") is None for item in captured if item[0] == "POST" and item[1] == "/v1/methods/" and item[3] and item[3].get("attributes", {}).get("prsMethodAddress") in method_codes)
    services = next(item for item in captured if item[1] == "/v1/connectors_app/services")
    assert services[0] == "GET"
    alarm_lists = [item for item in captured if item[1] == "/v1/alarms/" and item[0] == "GET"]
    assert ("fired", "false") in alarm_lists[-2][2]
    assert ("getChildren", "true") in alarm_lists[-2][2]
    assert ("format", "true") in alarm_lists[-2][2]
    assert ("parentId", "a1") in alarm_lists[-1][2]
    assert ("fired", "false") in alarm_lists[-1][2]
    assert ("start", "1") in alarm_lists[-1][2]
    assert ("finish", "2") in alarm_lists[-1][2]
    assert ("count", "5") in alarm_lists[-1][2]
    acks = [item[3] for item in captured if item[1] == "/v1/alarms/" and item[0] == "PUT"]
    assert acks[-1] == {"id": "a"}
    assert "x" not in acks[-1]
    log_tail = next(item for item in captured if item[1] == "/v1/connectors_app/service_log_tail" and item[0] == "GET")
    assert ("service", "methods_app") in log_tail[2]
    assert ("limit", "10") in log_tail[2]
    plain_tag = next(
        item for item in captured
        if item[0] == "POST" and item[1] == "/v1/tags/" and item[3] and item[3].get("attributes", {}).get("cn") == "t"
    )
    assert plain_tag[3]["attributes"]["prsValueTypeCode"] == 1
    assert "prsMaxLineDev" not in plain_tag[3]["attributes"]
    assert not any(item[1] == "/v1/dataStorages/" for item in captured)
    written = next(item for item in captured if item[0] == "POST" and item[1] == "/v1/data/")
    assert written[3] == {"data": [{"tagId": "t1", "data": [[1733570000000000, 1.5, 0]]}]}
    assert "tags" not in written[3]


def test_tag_create_writes_deviation_and_links_default_storage_once():
    captured = []
    ids = {"n": 0}

    async def fake_request(method, path, *, params=None, json_body=None):
        captured.append((method, path, params, json_body))
        if method == "GET" and path == "/v1/dataStorages/":
            asked = None
            if params:
                asked = next((value for key, value in params if key == "id"), None)
            if asked == "ds-1":
                return {"ok": True, "status": 200, "data": {"data": [{
                    "id": "ds-1",
                    "linkedTags": [{"tagId": "keep"}],
                }]}}
            if asked == "ds-default":
                return {"ok": True, "status": 200, "data": {"data": [{
                    "id": "ds-default",
                    "linkedTags": [{"tagId": "keep"}],
                }]}}
            return {"ok": True, "status": 200, "data": {"data": [{
                "id": "ds-default",
                "attributes": {"cn": ["psql"], "prsDefault": ["TRUE"]},
            }]}}
        if method == "GET" and path == "/v1/objects/":
            return {"ok": True, "status": 200, "data": {"data": []}}
        if method == "GET" and path == "/v1/tags/":
            filt = ""
            if params:
                filt = next((value for key, value in params if key == "filter"), "")
            if "Состояние" in filt:
                return {"ok": True, "status": 200, "data": {"data": [{"id": "tag-state"}]}}
            return {"ok": True, "status": 200, "data": {"data": []}}
        if method == "POST" and path == "/v1/tags/":
            ids["n"] += 1
            return {"ok": True, "status": 201, "data": {"id": f"tag-{ids['n']}"}}
        if method == "POST" and path == "/v1/objects/":
            ids["n"] += 1
            return {"ok": True, "status": 201, "data": {"id": f"obj-{ids['n']}"}}
        if method == "PUT":
            return {"ok": True, "status": 202, "data": None}
        return {"ok": False, "status": 500, "data": None}

    async def run():
        with patch.object(mcp_server, "_request", fake_request):
            created = await _unwrap(mcp_server.peresvet_tag_create)(
                cn="Скорость шпинделя",
                parent_id="machine",
                value_type_code=1,
                measure_units="rpm",
                max_line_dev=0.1,
                attrs={"prsDeviation": 9},
                link_to_default_storage=True,
            )
            assert created["data"]["id"] == "tag-1"
            assert created["storage_link"]["ok"] is True
            assert created["storage_link"]["linked"] == ["tag-1"]
            assert any("prsDeviation" in item for item in created["warnings"])

            tree = await _unwrap(mcp_server.peresvet_apply_hierarchy)(
                root_parent_id="root",
                link_to_default_storage=True,
                tree=[{
                    "cn": "Цех 2",
                    "children": [
                        {
                            "cn": "Станок 1",
                            "tags": [
                                {
                                    "cn": "Скорость шпинделя",
                                    "value_type_code": 1,
                                    "measure_units": "rpm",
                                    "max_line_dev": 0.1,
                                },
                                {
                                    "cn": "Состояние",
                                    "value_type_code": 0,
                                    "attrs": {"prsDeviation": "0.1"},
                                },
                            ],
                        },
                        {
                            "cn": "Станок 2",
                            "tags": [
                                {
                                    "cn": "Скорость шпинделя",
                                    "value_type_code": 1,
                                    "measure_units": "rpm",
                                    "max_line_dev": 0.1,
                                },
                                {"cn": "Режим", "value_type_code": 0},
                            ],
                        },
                    ],
                }],
            )
            assert tree["ok"] is True
            assert tree["data"]["storage_link"]["ok"] is True

            linked = await _unwrap(mcp_server.peresvet_tags_link_datastorage)(
                tag_ids=["keep", "fresh", "keep"],
                data_storage_id="ds-1",
            )
            assert linked["data"]["linked"] == ["fresh"]
            assert linked["data"]["already_linked"] == ["keep"]

    asyncio.run(run())

    speed = [
        item[3]["attributes"]
        for item in captured
        if item[0] == "POST" and item[1] == "/v1/tags/" and item[3]["attributes"]["cn"] == "Скорость шпинделя"
    ]
    assert len(speed) == 3
    assert all(item["prsMaxLineDev"] == 0.1 and item["prsMeasureUnits"] == "rpm" for item in speed)
    assert all("prsDeviation" not in item for item in speed)
    state_created = [
        item[3]["attributes"]
        for item in captured
        if item[0] == "POST" and item[1] == "/v1/tags/" and item[3]["attributes"]["cn"] == "Режим"
    ]
    assert len(state_created) == 1
    assert state_created[0]["prsValueTypeCode"] == 0
    assert "prsMaxLineDev" not in state_created[0]
    repaired = [
        item[3] for item in captured
        if item[0] == "PUT" and item[1] == "/v1/tags/"
    ]
    assert repaired == [{"id": "tag-state", "attributes": {"prsMaxLineDev": 0.1}}]
    storage_puts = [
        item[3] for item in captured
        if item[0] == "PUT" and item[1] == "/v1/dataStorages/"
    ]
    assert len(storage_puts) == 3
    assert storage_puts[0] == {"id": "ds-default", "linkedTags": [{"tagId": "tag-1"}]}
    tree_ids = [link["tagId"] for link in storage_puts[1]["linkedTags"]]
    assert storage_puts[1]["id"] == "ds-default"
    assert "tag-state" in tree_ids
    assert len(tree_ids) == 4
    assert storage_puts[2] == {"id": "ds-1", "linkedTags": [{"tagId": "fresh"}]}
    explicit = [
        item for item in captured
        if item[0] == "GET" and item[1] == "/v1/dataStorages/" and item[2] and ("id", "ds-1") in item[2]
    ]
    assert len(explicit) == 1


def test_storage_link_does_not_retry_when_links_cannot_be_read():
    captured = []

    async def fake_request(method, path, *, params=None, json_body=None):
        captured.append((method, path, params, json_body))
        if method == "POST":
            return {"ok": False, "status": 422, "data": {"detail": "rejected"}}
        if method == "GET" and path == "/v1/dataStorages/":
            asked = None
            if params:
                asked = next((value for key, value in params if key == "id"), None)
            if asked:
                return {"ok": False, "status": 503, "data": None}
            return {"ok": True, "status": 200, "data": {"data": [
                {"id": "plain", "attributes": {"prsDefault": ["FALSE"]}},
            ]}}
        return {"ok": True, "status": 200, "data": None}

    async def run():
        with patch.object(mcp_server, "_request", fake_request):
            failed = await _unwrap(mcp_server.peresvet_tag_create)(
                cn="Скорость",
                parent_id="machine",
                max_line_dev=0.1,
                link_to_default_storage=True,
            )
            assert failed["ok"] is False
            assert failed["storage_link"]["ok"] is False
            missing = await _unwrap(mcp_server.peresvet_tags_link_datastorage)(tag_ids=["tag-1"])
            assert missing["ok"] is False
            assert "prsDefault" in missing["data"]["error"]
            unsafe = await _unwrap(mcp_server.peresvet_tags_link_datastorage)(
                tag_ids=["tag-1", "  ", 1],
                data_storage_id="ds-1",
            )
            assert unsafe["ok"] is False
            assert "историю" in unsafe["data"]["error"]
            empty = await _unwrap(mcp_server.peresvet_tags_link_datastorage)(tag_ids=["  "])
            assert empty["ok"] is False

    asyncio.run(run())
    assert not any(item[0] == "PUT" for item in captured)


def test_node_commands_cover_read_update_move_copy_delete():
    captured = []

    async def fake_request(method, path, *, params=None, json_body=None):
        captured.append((method, path, params, json_body))
        return {"ok": True, "status": 202, "data": {"id": "new"}}

    async def run():
        with patch.object(mcp_server, "_request", fake_request):
            await _unwrap(mcp_server.peresvet_node_read)(
                "tags",
                base="prs",
                scope=2,
                filter={"cn": ["Насос*"]},
                attributes=["cn", "prsMaxLineDev", "prsMeasureUnits"],
                get_parent=True,
            )
            updated = await _unwrap(mcp_server.peresvet_node_update)(
                "tags",
                "tag-1",
                max_line_dev=0.1,
                measure_units="rpm",
                attrs={"prsDeviation": 5},
            )
            assert any("prsDeviation" in item for item in updated["warnings"])
            rejected = await _unwrap(mcp_server.peresvet_node_update)(
                "objects",
                "obj-1",
                max_line_dev=0.1,
            )
            assert rejected["ok"] is False
            await _unwrap(mcp_server.peresvet_node_move)("objects", "obj-1", "objects")
            await _unwrap(mcp_server.peresvet_node_copy)(
                "objects",
                "obj-1",
                parent_id="shop",
                cn="Цех 2",
            )
            await _unwrap(mcp_server.peresvet_node_delete)("objects", ["obj-1", "obj-2"])
            empty = await _unwrap(mcp_server.peresvet_node_update)("objects", "obj-1")
            assert empty["ok"] is False

    asyncio.run(run())
    read = next(item for item in captured if item[0] == "GET" and item[1] == "/v1/tags/")
    assert ("base", "prs") in read[2]
    assert ("scope", "2") in read[2]
    assert ("getParent", "true") in read[2]
    assert any(item[0] == "filter" and "Насос*" in item[1] for item in read[2])
    tag_put = next(item for item in captured if item[0] == "PUT" and item[1] == "/v1/tags/")
    assert tag_put[3]["attributes"]["prsMaxLineDev"] == 0.1
    assert tag_put[3]["attributes"]["prsMeasureUnits"] == "rpm"
    assert "prsDeviation" not in tag_put[3]["attributes"]
    moved = next(item for item in captured if item[0] == "PUT" and item[1] == "/v1/objects/" and item[3].get("parentId") == "objects")
    assert moved[3] == {"id": "obj-1", "parentId": "objects"}
    copied = next(item for item in captured if item[1] == "/v1/objects/copy")
    assert copied[3]["attributes"]["cn"] == "Цех 2"
    assert copied[3]["parentId"] == "shop"
    deleted = next(item for item in captured if item[0] == "DELETE")
    assert deleted[3] == {"id": ["obj-1", "obj-2"]}


def test_every_tool_docstring_states_the_request():
    import ast
    from pathlib import Path

    source = Path("src/mcp_server/server.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    missing = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.AsyncFunctionDef) or not node.name.startswith("peresvet_"):
            continue
        doc = ast.get_docstring(node) or ""
        if "Тело" not in doc and "Запрос" not in doc:
            missing.append(node.name)
    assert missing == []


def test_apply_hierarchy_tool_schema_is_not_recursive():
    import typing

    annotation = typing.get_type_hints(
        _unwrap(mcp_server.peresvet_apply_hierarchy),
        include_extras=True,
    )["tree"]
    tree_type = typing.get_args(annotation)[0]
    assert tree_type == list[dict[str, typing.Any]]


def test_apply_hierarchy_nests_objects_to_any_depth():
    captured = []

    async def fake_request(method, path, *, params=None, json_body=None):
        captured.append((method, path, params, json_body))
        if method == "GET" and path == "/v1/dataStorages/":
            asked = None
            if params:
                asked = next((value for key, value in params if key == "id"), None)
            if asked:
                return {"ok": True, "status": 200, "data": {"data": [{"id": asked, "linkedTags": []}]}}
            return {"ok": True, "status": 200, "data": {"data": [{
                "id": "ds-default",
                "attributes": {"prsDefault": ["TRUE"]},
            }]}}
        if method == "GET":
            return {"ok": True, "status": 200, "data": {"data": []}}
        if method == "POST" and path == "/v1/objects/":
            return {"ok": True, "status": 201, "data": {"id": "obj-" + json_body["attributes"]["cn"]}}
        if method == "POST" and path == "/v1/tags/":
            return {"ok": True, "status": 201, "data": {"id": "tag-" + json_body["attributes"]["cn"]}}
        if method == "PUT":
            return {"ok": True, "status": 202, "data": None}
        return {"ok": False, "status": 500, "data": None}

    async def run():
        with patch.object(mcp_server, "_request", fake_request):
            result = await _unwrap(mcp_server.peresvet_apply_hierarchy)(
                root_parent_id="root",
                tree=[{
                    "cn": "Площадка",
                    "tags": [{
                        "cn": "Температура",
                        "value_type_code": 1,
                        "measure_units": "°C",
                        "max_line_dev": 0.1,
                    }],
                    "children": [{
                        "cn": "Установка",
                        "children": [{
                            "cn": "Насос",
                            "tags": [
                                {"cn": "Давление", "value_type_code": 1, "measure_units": "bar", "max_line_dev": 0.1},
                                {"cn": "Состояние", "value_type_code": 0},
                            ],
                        }],
                    }],
                }],
            )
            assert result["ok"] is True

    asyncio.run(run())
    objects = {
        item[3]["attributes"]["cn"]: item[3]["parentId"]
        for item in captured
        if item[0] == "POST" and item[1] == "/v1/objects/"
    }
    assert objects == {
        "Площадка": "root",
        "Установка": "obj-Площадка",
        "Насос": "obj-Установка",
    }
    tags = {
        item[3]["attributes"]["cn"]: item[3]["parentId"]
        for item in captured
        if item[0] == "POST" and item[1] == "/v1/tags/"
    }
    assert tags["Температура"] == "obj-Площадка"
    assert tags["Давление"] == "obj-Насос"
    assert tags["Состояние"] == "obj-Насос"
    linked = next(item[3] for item in captured if item[0] == "PUT" and item[1] == "/v1/dataStorages/")
    assert {link["tagId"] for link in linked["linkedTags"]} == {
        "tag-Температура",
        "tag-Давление",
        "tag-Состояние",
    }
