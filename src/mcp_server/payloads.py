"""Pure helpers for Peresvet MCP tools (no FastMCP import)."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def extract_created_id(resp: dict[str, Any]) -> str | None:
    if not resp.get("ok"):
        return None
    data = resp.get("data")
    if isinstance(data, dict):
        v = data.get("id")
        if isinstance(v, str) and v.strip():
            return v
    return None


def as_str_list(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x) for x in v]
    return [str(v)]


def bool_str(v: Any) -> str:
    return "true" if bool(v) else "false"


def add_list(params: list[tuple[str, str]], key: str, values: Any) -> None:
    for x in as_str_list(values):
        if x is None:
            continue
        s = str(x)
        if s.strip() == "":
            continue
        params.append((key, s))


def crud_query_to_params(query: dict[str, Any]) -> list[tuple[str, str]]:
    """Convert a CRUD filter dict into normal query params (no ``q=``)."""
    params: list[tuple[str, str]] = []
    if "id" in query and query["id"] is not None:
        add_list(params, "id", query["id"])
    if "base" in query and query["base"] is not None:
        params.append(("base", str(query["base"])))
    if "deref" in query and query["deref"] is not None:
        params.append(("deref", bool_str(query["deref"])))
    if "scope" in query and query["scope"] is not None:
        params.append(("scope", str(query["scope"])))
    if "hierarchy" in query and query["hierarchy"] is not None:
        params.append(("hierarchy", bool_str(query["hierarchy"])))
    if "getParent" in query and query["getParent"] is not None:
        params.append(("getParent", bool_str(query["getParent"])))
    if "attributes" in query and query["attributes"] is not None:
        add_list(params, "attributes", query["attributes"])
    if "filter" in query and query["filter"] is not None:
        params.append(("filter", json.dumps(query["filter"], ensure_ascii=False)))

    for k in ("getLinkedTags", "getLinkedAlerts"):
        if k in query and query[k] is not None:
            params.append((k, bool_str(query[k])))

    return params


def query_value_to_str(value: Any) -> str:
    if isinstance(value, bool):
        return bool_str(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


DATA_QUERY_KNOWN_KEYS = frozenset(
    {
        "tagId",
        "start",
        "finish",
        "maxCount",
        "count",
        "timeStep",
        "format",
        "actual",
        "value",
        "params",
        "allRecordsAsValue",
    }
)
DATA_QUERY_BLOCKED_KEYS = frozenset({"evalContextTagId"})


def data_query_to_params(query: dict[str, Any]) -> list[tuple[str, str]]:
    params: list[tuple[str, str]] = []
    if "tagId" in query and query["tagId"] is not None:
        add_list(params, "tagId", query["tagId"])
    for k in ("start", "finish", "maxCount", "count", "timeStep", "format", "actual"):
        if k in query and query[k] is not None:
            params.append((k, query_value_to_str(query[k])))
    if "value" in query and query["value"] is not None:
        params.append(("value", query_value_to_str(query["value"])))
    if "params" in query and query["params"] is not None:
        params.append(("params", query_value_to_str(query["params"])))
    for k, v in query.items():
        if k in DATA_QUERY_KNOWN_KEYS or k in DATA_QUERY_BLOCKED_KEYS or v is None:
            continue
        params.append((k, query_value_to_str(v)))
    return params


def prepare_data_query(query: dict[str, Any] | None) -> list[tuple[str, str]]:
    q = dict(query or {})
    if "allRecordsAsValue" in q:
        params_obj = q.get("params")
        if not isinstance(params_obj, dict):
            params_obj = {}
        else:
            params_obj = dict(params_obj)
        params_obj["allRecordsAsValue"] = q["allRecordsAsValue"]
        q["params"] = params_obj
    return data_query_to_params(q)


def alarms_query_to_params(query: dict[str, Any]) -> list[tuple[str, str]]:
    params: list[tuple[str, str]] = []
    if "parentId" in query and query["parentId"] is not None:
        add_list(params, "parentId", query["parentId"])
    if query.get("alertId"):
        params.append(("alertId", str(query["alertId"])))
    for k in ("getChildren", "format", "fired"):
        if k in query and query[k] is not None:
            params.append((k, bool_str(query[k])))
    for k in ("start", "finish", "count"):
        if query.get(k) is not None and query.get(k) != "":
            params.append((k, str(query[k])))
    return params


def method_parameter_payload(parameter: dict[str, Any]) -> dict[str, Any]:
    if "attributes" in parameter:
        return parameter
    attrs: dict[str, Any] = {}
    if "cn" in parameter:
        attrs["cn"] = parameter["cn"]
    if "description" in parameter:
        attrs["description"] = parameter["description"]
    if "prsIndex" in parameter:
        attrs["prsIndex"] = parameter["prsIndex"]
    elif "index" in parameter:
        attrs["prsIndex"] = parameter["index"]
    if "prsActive" in parameter:
        attrs["prsActive"] = parameter["prsActive"]
    if "prsJsonConfigString" in parameter:
        attrs["prsJsonConfigString"] = parameter["prsJsonConfigString"]
    elif "config" in parameter:
        attrs["prsJsonConfigString"] = parameter["config"]
    if isinstance(parameter.get("attrs"), dict):
        attrs.update(parameter["attrs"])
    return {"attributes": attrs}


def operation_parameter_payload(parameter: dict[str, Any]) -> dict[str, Any]:
    if "attributes" in parameter:
        return parameter
    attrs: dict[str, Any] = {
        "cn": parameter.get("cn"),
        "prsJsonConfigString": parameter.get("prsJsonConfigString", parameter.get("config", {})),
    }
    if "description" in parameter:
        attrs["description"] = parameter["description"]
    if "prsActive" in parameter:
        attrs["prsActive"] = parameter["prsActive"]
    if isinstance(parameter.get("attrs"), dict):
        attrs.update(parameter["attrs"])
    return {"attributes": attrs}


def tag_operation_payload(operation: dict[str, Any]) -> dict[str, Any]:
    if "attributes" in operation:
        op = dict(operation)
        op["parameters"] = [operation_parameter_payload(p) for p in operation.get("parameters") or []]
        return op
    cfg = operation.get("prsJsonConfigString")
    if cfg is None:
        cfg = {
            "query": operation.get("query"),
        }
        for key, out_key in (
            ("timeoutMs", "timeoutMs"),
            ("timeout_ms", "timeoutMs"),
            ("maxRows", "maxRows"),
            ("max_rows", "maxRows"),
            ("version", "version"),
        ):
            if key in operation and operation[key] is not None:
                cfg[out_key] = operation[key]
    attrs: dict[str, Any] = {
        "cn": operation.get("cn"),
        "prsEntityTypeCode": operation.get("prsEntityTypeCode", operation.get("kind", 0)),
        "prsJsonConfigString": cfg,
    }
    if "prsActive" in operation:
        attrs["prsActive"] = operation["prsActive"]
    if isinstance(operation.get("attrs"), dict):
        attrs.update(operation["attrs"])
    return {
        "attributes": attrs,
        "parameters": [operation_parameter_payload(p) for p in operation.get("parameters") or []],
    }


def linked_tag_payload(link: dict[str, Any]) -> dict[str, Any]:
    if "tagId" not in link:
        raise ValueError("linked tag item requires tagId")
    attrs = link.get("attributes")
    if attrs is None:
        attrs = {}
    return {
        "tagId": link["tagId"],
        "attributes": attrs,
        "operations": [tag_operation_payload(op) for op in link.get("operations") or []],
    }


def copy_payload(
    *,
    source_id: str,
    parent_id: str | None = None,
    cn: str | None = None,
    attributes: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"sourceId": source_id}
    if parent_id is not None:
        body["parentId"] = parent_id
    attrs = dict(attributes or {})
    if cn is not None:
        attrs["cn"] = cn
    if attrs:
        body["attributes"] = attrs
    if extra:
        body.update(extra)
    return body


def alert_create_payload(
    *,
    parent_id: str,
    cn: str | None = None,
    description: str | None = None,
    value: Any = 10,
    high: bool = True,
    auto_ack: bool = True,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    attributes: dict[str, Any] = {
        "prsJsonConfigString": {
            "value": value,
            "high": high,
            "autoAck": auto_ack,
        }
    }
    if cn is not None:
        attributes["cn"] = cn
    if description is not None:
        attributes["description"] = description
    if attrs:
        extra_attrs = dict(attrs)
        extra_cfg = extra_attrs.pop("prsJsonConfigString", None)
        attributes.update(extra_attrs)
        if isinstance(extra_cfg, dict):
            attributes["prsJsonConfigString"].update(extra_cfg)
    return {"parentId": parent_id, "attributes": attributes}


def schedule_create_payload(
    *,
    cn: str | None = None,
    parent_id: str | None = None,
    description: str | None = None,
    start: str | None = None,
    interval_type: str = "hours",
    interval_value: int = 1,
    end: str | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "interval_type": interval_type,
        "interval_value": interval_value,
    }
    if start is not None:
        cfg["start"] = start
    if end is not None:
        cfg["end"] = end
    attributes: dict[str, Any] = {"prsJsonConfigString": cfg}
    if cn is not None:
        attributes["cn"] = cn
    if description is not None:
        attributes["description"] = description
    if attrs:
        extra_attrs = dict(attrs)
        extra_cfg = extra_attrs.pop("prsJsonConfigString", None)
        attributes.update(extra_attrs)
        if isinstance(extra_cfg, dict):
            attributes["prsJsonConfigString"].update(extra_cfg)
    payload: dict[str, Any] = {"attributes": attributes}
    if parent_id is not None:
        payload["parentId"] = parent_id
    return payload


def connector_linked_tag_payload(link: dict[str, Any]) -> dict[str, Any]:
    if "tagId" not in link:
        raise ValueError("linked tag item requires tagId")
    if "attributes" in link:
        return {"tagId": link["tagId"], "attributes": link["attributes"]}
    cfg = link.get("prsJsonConfigString")
    if cfg is None:
        cfg = link.get("config")
    if cfg is None:
        cfg = {}
    else:
        cfg = dict(cfg)
    if "source" in link and "source" not in cfg:
        cfg["source"] = link["source"]
    for key in ("maxDev", "JSONata", "frequency"):
        if key in link and key not in cfg:
            cfg[key] = link[key]
    attrs: dict[str, Any] = {"prsJsonConfigString": cfg}
    if "cn" in link:
        attrs["cn"] = link["cn"]
    if "description" in link:
        attrs["description"] = link["description"]
    if isinstance(link.get("attrs"), dict):
        attrs.update(link["attrs"])
    return {"tagId": link["tagId"], "attributes": attrs}


def connector_create_payload(
    *,
    cn: str | None = None,
    parent_id: str | None = None,
    description: str | None = None,
    config: dict[str, Any] | None = None,
    linked_tags: list[dict[str, Any]] | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    attributes: dict[str, Any] = {
        "prsJsonConfigString": dict(config or {}),
    }
    if cn is not None:
        attributes["cn"] = cn
    if description is not None:
        attributes["description"] = description
    if attrs:
        extra_attrs = dict(attrs)
        extra_cfg = extra_attrs.pop("prsJsonConfigString", None)
        attributes.update(extra_attrs)
        if isinstance(extra_cfg, dict):
            attributes["prsJsonConfigString"].update(extra_cfg)
    payload: dict[str, Any] = {
        "attributes": attributes,
        "linkedTags": [connector_linked_tag_payload(link) for link in linked_tags or []],
    }
    if parent_id is not None:
        payload["parentId"] = parent_id
    return payload


def connector_update_payload(
    *,
    connector_id: str,
    cn: str | None = None,
    description: str | None = None,
    config: dict[str, Any] | None = None,
    linked_tags: list[dict[str, Any]] | None = None,
    unlink_tags: list[str] | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    attributes: dict[str, Any] = {}
    if cn is not None:
        attributes["cn"] = cn
    if description is not None:
        attributes["description"] = description
    if config is not None:
        attributes["prsJsonConfigString"] = dict(config)
    if attrs:
        extra_attrs = dict(attrs)
        extra_cfg = extra_attrs.pop("prsJsonConfigString", None)
        attributes.update(extra_attrs)
        if isinstance(extra_cfg, dict):
            cfg = attributes.get("prsJsonConfigString")
            if not isinstance(cfg, dict):
                cfg = {}
            cfg.update(extra_cfg)
            attributes["prsJsonConfigString"] = cfg
    payload: dict[str, Any] = {"id": connector_id}
    if attributes:
        payload["attributes"] = attributes
    if linked_tags is not None:
        payload["linkedTags"] = [connector_linked_tag_payload(link) for link in linked_tags]
    if unlink_tags is not None:
        payload["unlinkTags"] = unlink_tags
    return payload


def user_folder_query_to_params(query: dict[str, Any]) -> list[tuple[str, str]]:
    """Query string for listing ``prsFolder`` via the branch entity API."""
    params: list[tuple[str, str]] = []
    if query.get("id") is not None:
        add_list(params, "id", query["id"])
    if query.get("base") is not None:
        params.append(("base", str(query["base"])))
    if query.get("scope") is not None:
        params.append(("scope", str(query["scope"])))
    if query.get("getParent") is not None:
        params.append(("getParent", "true" if query["getParent"] else "false"))
    if query.get("attributes") is not None:
        add_list(params, "attributes", query["attributes"])
    if query.get("filter") is not None:
        params.append(("filter", json.dumps(query["filter"], ensure_ascii=False)))
    return params


def user_folder_payload(
    *,
    cn: str | None = None,
    parent_id: str | None = None,
    description: str | None = None,
    folder_id: str | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    attributes: dict[str, Any] = {}
    if cn is not None:
        attributes["cn"] = cn
    if description is not None:
        attributes["description"] = description
    if attrs:
        attributes.update(attrs)
    body: dict[str, Any] = {}
    if folder_id is not None:
        body["id"] = folder_id
    if parent_id is not None:
        body["parentId"] = parent_id
    if attributes:
        body["attributes"] = attributes
    return body


def method_folder_query_to_params(query: dict[str, Any]) -> list[tuple[str, str]]:
    """Query string for `GET /v1/methods/folders` (no deref/hierarchy flags)."""
    params: list[tuple[str, str]] = []
    if query.get("id") is not None:
        add_list(params, "id", query["id"])
    if query.get("base") is not None:
        params.append(("base", str(query["base"])))
    if query.get("scope") is not None:
        params.append(("scope", str(query["scope"])))
    if query.get("attributes") is not None:
        add_list(params, "attributes", query["attributes"])
    if query.get("filter") is not None:
        params.append(("filter", json.dumps(query["filter"], ensure_ascii=False)))
    return params


def method_folder_payload(
    *,
    cn: str | None = None,
    parent_id: str | None = None,
    description: str | None = None,
    folder_id: str | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    attributes: dict[str, Any] = {}
    if cn is not None:
        attributes["cn"] = cn
    if description is not None:
        attributes["description"] = description
    if attrs:
        attributes.update(attrs)
    body: dict[str, Any] = {}
    if folder_id is not None:
        body["id"] = folder_id
    if parent_id is not None:
        body["parentId"] = parent_id
    if attributes:
        body["attributes"] = attributes
    return body


def method_description_payload(
    *,
    yaml_text: str,
    parent_id: str | None = None,
    probe: bool = False,
) -> dict[str, Any]:
    body: dict[str, Any] = {"yaml": yaml_text, "probe": probe}
    if parent_id not in (None, "", "methods"):
        body["parentId"] = parent_id
    return body


def ptz_command_payload(
    *,
    tag_id: str,
    action: str = "status",
    pan: float | None = None,
    tilt: float | None = None,
    zoom: float | None = None,
    token: str | None = None,
    image: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"tagId": tag_id, "action": action}
    if pan is not None:
        body["pan"] = pan
    if tilt is not None:
        body["tilt"] = tilt
    if zoom is not None:
        body["zoom"] = zoom
    if token is not None:
        body["token"] = token
    if image:
        for key, value in image.items():
            if key in {"tagId", "action"} or value is None:
                continue
            body[key] = value
    return body


def service_log_params(
    services: list[str] | None = None,
    *,
    limit: int | None = None,
    clear: bool | None = None,
) -> list[tuple[str, str]]:
    params: list[tuple[str, str]] = []
    add_list(params, "service", services)
    if limit is not None:
        params.append(("limit", str(limit)))
    if clear is not None:
        params.append(("clear", bool_str(clear)))
    return params


def auth_headers(bearer_token: str | None) -> dict[str, str]:
    token = (bearer_token or "").strip()
    if not token:
        return {}
    if token.lower().startswith("bearer "):
        return {"Authorization": token}
    return {"Authorization": f"Bearer {token}"}


# Имена, которые модель подставляет вместо prsMaxLineDev. Такого атрибута
# в LDAP нет: API его отбрасывает, и значимое отклонение не сохраняется.
PRS_MAX_LINE_DEV_ALIASES = (
    "prsDeviation",
    "deviation",
    "maxDeviation",
    "prsMaxDeviation",
)


def coerce_max_line_dev(value: Any) -> float | None:
    """Число для ``prsMaxLineDev``. ``None`` и нечисло оставляют поле пустым."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip().replace(",", ".")
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None
    return None


def tag_attributes(
    *,
    cn: str,
    value_type_code: int = 1,
    description: str | None = None,
    default_value: Any | None = None,
    measure_units: str | None = None,
    max_line_dev: Any | None = None,
    prs_step: bool | None = None,
    prs_update: bool | None = None,
    prs_active: bool | None = None,
    attrs: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Атрибуты ``POST /v1/tags/`` и предупреждения о неверном имени отклонения.

    Значимое отклонение пишется только в ``prsMaxLineDev``. Явный
    ``max_line_dev`` важнее одноимённого ключа в ``attrs`` и важнее псевдонимов.
    """
    warnings: list[str] = []
    attributes: dict[str, Any] = {"cn": cn, "prsValueTypeCode": int(value_type_code)}
    if description is not None:
        attributes["description"] = description
    if default_value is not None:
        attributes["prsDefaultValue"] = default_value
    if measure_units is not None:
        attributes["prsMeasureUnits"] = measure_units
    if prs_step is not None:
        attributes["prsStep"] = prs_step
    if prs_update is not None:
        attributes["prsUpdate"] = prs_update
    if prs_active is not None:
        attributes["prsActive"] = prs_active

    extra = dict(attrs or {})
    alias_raw: Any = None
    alias_names: list[str] = []
    for key in PRS_MAX_LINE_DEV_ALIASES:
        if key not in extra:
            continue
        alias_names.append(key)
        if alias_raw is None:
            alias_raw = extra[key]
        extra.pop(key)
    if alias_names:
        warnings.append(
            "Атрибута "
            + ", ".join(alias_names)
            + " нет. Значимое отклонение записывается в prsMaxLineDev."
        )

    explicit = coerce_max_line_dev(max_line_dev)
    if explicit is None and "prsMaxLineDev" in extra:
        explicit = coerce_max_line_dev(extra.get("prsMaxLineDev"))
    if explicit is None and alias_raw is not None:
        explicit = coerce_max_line_dev(alias_raw)
    if explicit is not None:
        attributes["prsMaxLineDev"] = explicit
        extra.pop("prsMaxLineDev", None)
    elif max_line_dev is not None or alias_raw is not None or "prsMaxLineDev" in extra:
        warnings.append(
            "Значимое отклонение не разобрано как число и не записано. "
            "Передайте max_line_dev числом, например 0.1."
        )
        extra.pop("prsMaxLineDev", None)
    attributes.update(extra)
    return attributes, warnings


def tag_update_attributes(
    *,
    measure_units: str | None = None,
    max_line_dev: Any | None = None,
    prs_step: bool | None = None,
    prs_update: bool | None = None,
    prs_active: bool | None = None,
    attrs: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Поля для ``PUT`` уже существующего тега.

    Имя не меняется. Тип значения меняется только отдельным полем
    ``peresvet_node_update``, не при повторном создании дерева.
    """
    full, warnings = tag_attributes(
        cn="_",
        measure_units=measure_units,
        max_line_dev=max_line_dev,
        prs_step=prs_step,
        prs_update=prs_update,
        prs_active=prs_active,
        attrs=attrs,
    )
    patch: dict[str, Any] = {}
    if measure_units is not None and "prsMeasureUnits" in full:
        patch["prsMeasureUnits"] = full["prsMeasureUnits"]
    if prs_step is not None:
        patch["prsStep"] = prs_step
    if prs_update is not None:
        patch["prsUpdate"] = prs_update
    if prs_active is not None:
        patch["prsActive"] = prs_active
    wants_dev = max_line_dev is not None or any(
        key in (attrs or {}) for key in (*PRS_MAX_LINE_DEV_ALIASES, "prsMaxLineDev")
    )
    if wants_dev and "prsMaxLineDev" in full:
        patch["prsMaxLineDev"] = full["prsMaxLineDev"]
    return patch, warnings


def default_datastorage_id(items: list[dict[str, Any]]) -> str | None:
    """Id хранилища с ``prsDefault=true`` среди узлов ``GET /v1/dataStorages/``."""
    for item in items:
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") or {}
        raw = attrs.get("prsDefault")
        if isinstance(raw, list):
            raw = raw[0] if raw else None
        if raw in (True, "TRUE", "true", "1", 1) and isinstance(item.get("id"), str):
            storage_id = item["id"].strip()
            if storage_id:
                return storage_id
    return None


def linked_tag_ids_from_storage(item: dict[str, Any]) -> set[str]:
    """Id тегов, уже привязанных к хранилищу. Повторная привязка стирает историю."""
    found: set[str] = set()
    for link in item.get("linkedTags") or []:
        if isinstance(link, str) and link.strip():
            found.add(link.strip())
            continue
        if not isinstance(link, dict):
            continue
        tag_id = link.get("tagId") or link.get("id")
        if isinstance(tag_id, str) and tag_id.strip():
            found.add(tag_id.strip())
    return found


def datastorage_link_body(storage_id: str, tag_ids: list[str]) -> dict[str, Any]:
    return {
        "id": storage_id,
        "linkedTags": [{"tagId": tag_id} for tag_id in tag_ids],
    }


_OBJECT_NODE_KEYS = frozenset({"cn", "description", "attrs", "tags", "children"})
_TAG_NODE_KEYS = frozenset({
    "cn",
    "description",
    "value_type_code",
    "default_value",
    "measure_units",
    "max_line_dev",
    "prs_step",
    "prs_update",
    "attrs",
})


class HierarchyTag(BaseModel):
    """Тег внутри ``peresvet_apply_hierarchy``.

    Поля ниже — это контракт для агента: имена параметров, не выдуманные
    атрибуты LDAP. Значимое отклонение — ``max_line_dev`` (``prsMaxLineDev``).
    """

    model_config = ConfigDict(extra="allow")

    cn: str = Field(description="Имя тега. Уникально среди тегов этого объекта.")
    description: str | None = Field(None, description="Описание тега.")
    value_type_code: int = Field(
        1,
        description=(
            "Тип значения, атрибут prsValueTypeCode. "
            "0 целое, 1 вещественное, 2 строка, 3 дискретное, 4 json, "
            "5 таблица, 6 видеопоток."
        ),
    )
    measure_units: str | None = Field(
        None,
        description="Единицы измерения, атрибут prsMeasureUnits. Пример: rpm.",
    )
    max_line_dev: float | None = Field(
        None,
        description=(
            "Значимое отклонение, атрибут prsMaxLineDev. "
            "Для чисел значение, отличающееся меньше чем на эту величину, не пишется. "
            "0 — писать всё. Атрибута prsDeviation нет: платформа его отбросит."
        ),
    )
    default_value: Any | None = Field(
        None,
        description="Начальное значение, атрибут prsDefaultValue.",
    )
    prs_step: bool | None = Field(
        None,
        description="Шаговый тег, атрибут prsStep. true — между точками значение не интерполируется.",
    )
    prs_update: bool | None = Field(
        None,
        description="Атрибут prsUpdate. true — новая точка с той же меткой времени заменяет старую.",
    )
    attrs: dict[str, Any] | None = Field(
        None,
        description="Прочие известные атрибуты. Значимое отклонение передавайте полем max_line_dev.",
    )


class HierarchyObject(BaseModel):
    """Проверка узла внутри сервера.

    В схему MCP этот тип не отдаётся: ``children`` ссылается на тот же
    класс, и клиент на JavaScript разворачивает ссылку без конца,
    пока не кончится стек.
    """

    model_config = ConfigDict(extra="allow")

    cn: str = Field(description="Имя объекта. Уникально среди объектов этого родителя.")
    description: str | None = Field(None, description="Описание объекта.")
    attrs: dict[str, Any] | None = Field(
        None,
        description="Прочие атрибуты объекта: prsActive, prsIndex, prsDefault, prsJsonConfigString.",
    )
    tags: list[HierarchyTag] = Field(
        default_factory=list,
        description="Теги, лежащие прямо в этом объекте.",
    )
    children: list["HierarchyObject"] = Field(
        default_factory=list,
        description="Вложенные объекты любой глубины. У каждого свои tags и свои children.",
    )


HierarchyObject.model_rebuild()


def fold_unknown_attributes(node: dict[str, Any], known: frozenset[str]) -> dict[str, Any]:
    """Неизвестные ключи узла уходят в ``attrs``, чтобы псевдоним отклонения не потерялся."""
    data = dict(node)
    attrs = dict(data.get("attrs") or {})
    for key in list(data):
        if key in known:
            continue
        attrs.setdefault(key, data.pop(key))
    data["attrs"] = attrs or None
    return data


def coerce_hierarchy_node(node: Any) -> dict[str, Any]:
    if isinstance(node, HierarchyObject):
        data = node.model_dump()
    else:
        data = HierarchyObject.model_validate(node).model_dump()
    data = fold_unknown_attributes(data, _OBJECT_NODE_KEYS)
    data["tags"] = [
        fold_unknown_attributes(tag, _TAG_NODE_KEYS) for tag in (data.get("tags") or [])
    ]
    data["children"] = [coerce_hierarchy_node(child) for child in (data.get("children") or [])]
    return data


def node_update_body(
    *,
    node_id: str,
    cn: str | None = None,
    description: str | None = None,
    prs_active: bool | None = None,
    prs_default: bool | None = None,
    prs_index: int | None = None,
    prs_entity_type_code: int | None = None,
    parent_id: str | None = None,
    value_type_code: int | None = None,
    measure_units: str | None = None,
    max_line_dev: Any | None = None,
    prs_step: bool | None = None,
    prs_update: bool | None = None,
    default_value: Any | None = None,
    attrs: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Тело ``PUT /v1/<сущность>/``: только переданные поля."""
    attributes: dict[str, Any] = {}
    if cn is not None:
        attributes["cn"] = cn
    if description is not None:
        attributes["description"] = description
    if prs_active is not None:
        attributes["prsActive"] = prs_active
    if prs_default is not None:
        attributes["prsDefault"] = prs_default
    if prs_index is not None:
        attributes["prsIndex"] = prs_index
    if prs_entity_type_code is not None:
        attributes["prsEntityTypeCode"] = prs_entity_type_code
    if value_type_code is not None:
        attributes["prsValueTypeCode"] = int(value_type_code)
    if default_value is not None:
        attributes["prsDefaultValue"] = default_value
    patch, warnings = tag_update_attributes(
        measure_units=measure_units,
        max_line_dev=max_line_dev,
        prs_step=prs_step,
        prs_update=prs_update,
        attrs=attrs,
    )
    for key, value in patch.items():
        attributes.setdefault(key, value)
    extra = dict(attrs or {})
    for key in (*PRS_MAX_LINE_DEV_ALIASES, "prsMaxLineDev"):
        extra.pop(key, None)
    attributes.update(extra)
    body: dict[str, Any] = {"id": node_id}
    if parent_id is not None:
        body["parentId"] = parent_id
    if attributes:
        body["attributes"] = attributes
    return body, warnings


def node_delete_body(node_id: str | list[str]) -> dict[str, Any]:
    if isinstance(node_id, str):
        return {"id": [node_id]}
    return {"id": list(node_id)}


class TagDataWrite(BaseModel):
    """Одна запись ``POST /v1/data/``. Корень запроса — ключ ``data``, не ``tags``."""

    model_config = ConfigDict(extra="forbid")

    tagId: str = Field(description="UUID тега.")
    data: list[list[Any]] = Field(
        description=(
            "Точки [x, y] или [x, y, q]. "
            "x — время: микросекунды Unix или строка ISO8601. "
            "y — значение. "
            "q — код качества: 0 или отсутствие q — хорошее значение; "
            "1 хорошим качеством не является; "
            "100 — нет связи платформы с коннектором, "
            "101 — связь восстановлена, 102 — нет связи коннектора с источником, "
            "103 — плохие данные источника. "
            "Короткая точка [y] пишет значение на текущий момент. "
            "Первый элемент — время, не значение."
        ),
    )
    operation: str | None = Field(
        None,
        description="Имя SET-операции интеграционного тега. У обычного тега не передаётся.",
    )
    params: dict[str, Any] | None = Field(
        None,
        description="Параметры интеграционной операции. У обычного тега не передаются.",
    )


def data_set_body(items: list[Any]) -> dict[str, Any]:
    """Тело ``POST /v1/data/``: ``{"data": [{"tagId", "data": [[x, y, q]]}]}``."""
    rows: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, TagDataWrite):
            row = item
        else:
            row = TagDataWrite.model_validate(item)
        rows.append(row.model_dump(exclude_none=True))
    return {"data": rows}
