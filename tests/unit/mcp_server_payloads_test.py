from src.mcp_server.payloads import (
    alert_create_payload,
    alarms_query_to_params,
    auth_headers,
    connector_create_payload,
    connector_linked_tag_payload,
    connector_update_payload,
    copy_payload,
    crud_query_to_params,
    extract_created_id,
    linked_tag_payload,
    method_parameter_payload,
    method_description_payload,
    method_folder_payload,
    method_folder_query_to_params,
    prepare_data_query,
    ptz_command_payload,
    schedule_create_payload,
    service_log_params,
)


def test_crud_query_to_params_repeats_ids_and_flags():
    params = dict(
        crud_query_to_params(
            {
                "id": ["a", "b"],
                "base": "root",
                "scope": 2,
                "hierarchy": True,
                "getParent": False,
                "getLinkedTags": True,
                "filter": {"cn": ["pump"]},
            }
        )
    )
    assert params["base"] == "root"
    assert params["scope"] == "2"
    assert params["hierarchy"] == "true"
    assert params["getParent"] == "false"
    assert params["getLinkedTags"] == "true"
    assert '"cn"' in params["filter"]
    ids = [v for k, v in crud_query_to_params({"id": ["a", "b"]}) if k == "id"]
    assert ids == ["a", "b"]


def test_prepare_data_query_maps_all_records_and_blocks_eval_context():
    params = dict(
        prepare_data_query(
            {
                "tagId": "tag-1",
                "allRecordsAsValue": False,
                "calendarTagId": "cal-1",
                "evalContextTagId": "must-not-pass",
            }
        )
    )
    assert params["tagId"] == "tag-1"
    assert params["calendarTagId"] == "cal-1"
    assert "evalContextTagId" not in params
    assert '"allRecordsAsValue": false' in params["params"] or params["params"].endswith("false}")


def test_copy_payload_shapes():
    obj = copy_payload(source_id="src", parent_id="parent", attributes={"cn": "copy"})
    assert obj == {"sourceId": "src", "parentId": "parent", "attributes": {"cn": "copy"}}
    conn = copy_payload(source_id="src", extra={"copyLinkedTags": True})
    assert conn == {"sourceId": "src", "copyLinkedTags": True}


def test_alert_and_schedule_payloads():
    alert = alert_create_payload(parent_id="tag-1", cn="hi", value=42, high=False, auto_ack=False)
    assert alert["parentId"] == "tag-1"
    cfg = alert["attributes"]["prsJsonConfigString"]
    assert cfg == {"value": 42, "high": False, "autoAck": False}
    schedule = schedule_create_payload(
        cn="hourly",
        start="2026-01-01T00:00:00",
        interval_type="minutes",
        interval_value=15,
        end="2026-01-02T00:00:00",
    )
    assert schedule["attributes"]["cn"] == "hourly"
    assert schedule["attributes"]["prsJsonConfigString"]["interval_type"] == "minutes"
    assert schedule["attributes"]["prsJsonConfigString"]["interval_value"] == 15


def test_alarms_query_repeats_parent_ids():
    params = alarms_query_to_params(
        {"parentId": ["o1", "o2"], "getChildren": True, "fired": False, "format": True}
    )
    parent_ids = [v for k, v in params if k == "parentId"]
    assert parent_ids == ["o1", "o2"]
    as_dict = dict(params)
    assert as_dict["getChildren"] == "true"
    assert as_dict["fired"] == "false"
    assert as_dict["format"] == "true"


def test_connector_linked_tag_compact_and_explicit():
    compact = connector_linked_tag_payload(
        {"tagId": "t1", "source": {"topic": "a/b"}, "maxDev": 0.1, "cn": "link"}
    )
    assert compact["tagId"] == "t1"
    assert compact["attributes"]["cn"] == "link"
    assert compact["attributes"]["prsJsonConfigString"]["source"] == {"topic": "a/b"}
    assert compact["attributes"]["prsJsonConfigString"]["maxDev"] == 0.1

    explicit = connector_linked_tag_payload(
        {"tagId": "t2", "attributes": {"prsJsonConfigString": {"source": {}}}}
    )
    assert explicit["attributes"]["prsJsonConfigString"] == {"source": {}}


def test_connector_create_and_update_payloads():
    created = connector_create_payload(
        cn="mqtt",
        config={"broker": "mqtt://rabbitmq"},
        linked_tags=[{"tagId": "t1", "source": {"topic": "x"}}],
    )
    assert created["attributes"]["cn"] == "mqtt"
    assert created["attributes"]["prsJsonConfigString"]["broker"] == "mqtt://rabbitmq"
    assert created["linkedTags"][0]["tagId"] == "t1"

    updated = connector_update_payload(
        connector_id="c1",
        unlink_tags=["t1"],
        linked_tags=[{"tagId": "t2", "config": {"source": {"topic": "y"}}}],
    )
    assert updated["id"] == "c1"
    assert updated["unlinkTags"] == ["t1"]
    assert updated["linkedTags"][0]["attributes"]["prsJsonConfigString"]["source"]["topic"] == "y"


def test_method_parameter_and_integrational_link():
    param = method_parameter_payload({"cn": "start", "config": {"JSONata": "$.start"}, "index": 0})
    assert param["attributes"]["cn"] == "start"
    assert param["attributes"]["prsIndex"] == 0
    assert param["attributes"]["prsJsonConfigString"] == {"JSONata": "$.start"}

    link = linked_tag_payload(
        {
            "tagId": "t1",
            "operations": [
                {
                    "cn": "select",
                    "query": "select 1",
                    "parameters": [{"cn": "start", "config": {"JSONata": "$.start"}}],
                }
            ],
        }
    )
    op = link["operations"][0]
    assert op["attributes"]["cn"] == "select"
    assert op["attributes"]["prsJsonConfigString"]["query"] == "select 1"
    assert op["parameters"][0]["attributes"]["cn"] == "start"


def test_extract_created_id_and_auth_headers():
    assert extract_created_id({"ok": True, "data": {"id": "abc"}}) == "abc"
    assert extract_created_id({"ok": False, "data": {"id": "abc"}}) is None
    assert auth_headers("") == {}
    assert auth_headers("tok") == {"Authorization": "Bearer tok"}
    assert auth_headers("Bearer tok") == {"Authorization": "Bearer tok"}


def test_method_catalog_and_ptz_payloads():
    folder = method_folder_payload(cn="stdlib", description="Арифметика")
    assert folder == {"attributes": {"cn": "stdlib", "description": "Арифметика"}}
    nested = method_folder_payload(folder_id="f1", parent_id="p1", cn="inner")
    assert nested["id"] == "f1"
    assert nested["parentId"] == "p1"
    params = dict(method_folder_query_to_params({"base": "root", "scope": 2, "filter": {"cn": ["stdlib"]}}))
    assert params["base"] == "root"
    assert params["scope"] == "2"
    assert '"cn"' in params["filter"]
    imported = method_description_payload(yaml_text="folders: []", parent_id="methods", probe=True)
    assert imported == {"yaml": "folders: []", "probe": True}
    rooted = method_description_payload(yaml_text="methods: []", parent_id="folder-1")
    assert rooted["parentId"] == "folder-1"
    assert rooted["probe"] is False
    move = ptz_command_payload(tag_id="tag-1", action="move", pan=0.5, tilt=-1, zoom=0)
    assert move == {"tagId": "tag-1", "action": "move", "pan": 0.5, "tilt": -1, "zoom": 0}
    image = ptz_command_payload(
        tag_id="tag-1",
        action="image_set",
        image={"brightness": 40, "tagId": "ignored", "irCut": None},
    )
    assert image == {"tagId": "tag-1", "action": "image_set", "brightness": 40}
    log_params = service_log_params(["methods_app", "tags_app"], limit=20, clear=False)
    assert log_params == [("service", "methods_app"), ("service", "tags_app"), ("limit", "20"), ("clear", "false")]


def test_tag_deviation_is_prs_max_line_dev_and_storage_link_skips_existing():
    from src.mcp_server.payloads import (
        datastorage_link_body,
        default_datastorage_id,
        linked_tag_ids_from_storage,
        tag_attributes,
        tag_update_attributes,
    )

    attributes, warnings = tag_attributes(
        cn="Скорость шпинделя",
        value_type_code=1,
        measure_units="rpm",
        max_line_dev=0.1,
        attrs={"prsDeviation": 5},
    )
    assert attributes["prsMeasureUnits"] == "rpm"
    assert attributes["prsMaxLineDev"] == 0.1
    assert attributes["prsValueTypeCode"] == 1
    assert "prsDeviation" not in attributes
    assert any("prsDeviation" in item for item in warnings)

    aliased, alias_warnings = tag_attributes(
        cn="Состояние",
        value_type_code=0,
        attrs={"prsDeviation": "0,1"},
    )
    assert aliased["prsMaxLineDev"] == 0.1
    assert aliased["prsValueTypeCode"] == 0
    assert alias_warnings

    patch, _patch_warnings = tag_update_attributes(attrs={"prsDeviation": 0.1}, measure_units="rpm")
    assert patch == {"prsMeasureUnits": "rpm", "prsMaxLineDev": 0.1}
    assert tag_update_attributes()[0] == {}

    storage_id = default_datastorage_id([
        {"id": "other", "attributes": {"prsDefault": ["FALSE"]}},
        {"id": "ds-default", "attributes": {"prsDefault": ["TRUE"]}},
    ])
    assert storage_id == "ds-default"
    assert default_datastorage_id([{"id": "plain", "attributes": {"cn": ["psql"]}}]) is None

    linked = linked_tag_ids_from_storage({
        "linkedTags": [{"tagId": "old"}, "bare", {"id": "also"}],
    })
    assert linked == {"old", "bare", "also"}
    assert datastorage_link_body("ds-default", ["new"]) == {
        "id": "ds-default",
        "linkedTags": [{"tagId": "new"}],
    }


def test_data_set_body_uses_data_key_and_xyq_order():
    from src.mcp_server.payloads import TagDataWrite, data_set_body

    body = data_set_body([
        {
            "tagId": "01b41fe4-85b6-1041-9931-e5ebec3c50d5",
            "data": [[1733570000000000, 123.0, 0]],
        }
    ])
    assert body == {
        "data": [{
            "tagId": "01b41fe4-85b6-1041-9931-e5ebec3c50d5",
            "data": [[1733570000000000, 123.0, 0]],
        }]
    }
    assert "tags" not in body
    point = TagDataWrite.model_json_schema()["properties"]["data"]["description"]
    assert "x — время" in point
    assert "Первый элемент — время" in point


def test_hierarchy_schema_names_deviation_and_node_commands():
    from src.mcp_server.payloads import (
        HierarchyTag,
        coerce_hierarchy_node,
        copy_payload,
        node_delete_body,
        node_update_body,
    )

    description = HierarchyTag.model_json_schema()["properties"]["max_line_dev"]["description"]
    assert "prsMaxLineDev" in description
    assert "prsDeviation" in description
    node = coerce_hierarchy_node({
        "cn": "Площадка",
        "tags": [{"cn": "Температура", "value_type_code": 1}],
        "children": [{
            "cn": "Установка",
            "children": [{
                "cn": "Насос",
                "tags": [{
                    "cn": "Давление",
                    "value_type_code": 1,
                    "measure_units": "bar",
                    "prsDeviation": 0.1,
                }],
            }],
        }],
    })
    assert node["tags"][0]["cn"] == "Температура"
    tag = node["children"][0]["children"][0]["tags"][0]
    assert tag["attrs"]["prsDeviation"] == 0.1
    assert tag["measure_units"] == "bar"
    body, warnings = node_update_body(node_id="tag-1", max_line_dev=0.1, cn="Скорость")
    assert body == {"id": "tag-1", "attributes": {"cn": "Скорость", "prsMaxLineDev": 0.1}}
    assert warnings == []
    assert node_delete_body("obj-1") == {"id": ["obj-1"]}
    assert copy_payload(source_id="s", parent_id="objects", cn="Цех 2")["attributes"]["cn"] == "Цех 2"
