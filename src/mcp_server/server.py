import asyncio
import json
import os
from typing import Annotated, Any, Literal, Mapping, Sequence, Tuple

import aiohttp
from fastmcp import FastMCP
from pydantic import Field, ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse

from .payloads import (
    add_list,
    alert_create_payload,
    alarms_query_to_params,
    auth_headers,
    bool_str,
    connector_create_payload,
    connector_update_payload,
    coerce_hierarchy_node,
    copy_payload,
    crud_query_to_params,
    TagDataWrite,
    data_set_body,
    datastorage_link_body,
    default_datastorage_id,
    extract_created_id,
    linked_tag_ids_from_storage,
    linked_tag_payload,
    tag_attributes,
    tag_update_attributes,
    method_description_payload,
    method_folder_payload,
    method_folder_query_to_params,
    user_folder_payload,
    user_folder_query_to_params,
    method_parameter_payload,
    node_delete_body,
    node_update_body,
    prepare_data_query,
    ptz_command_payload,
    schedule_create_payload,
    service_log_params,
)


CrudEntity = Literal[
    "objects",
    "tags",
    "alerts",
    "methods",
    "connectors",
    "schedules",
    "dataStorages",
]


def _env(name: str, default: str) -> str:
    v = os.getenv(name)
    return default if v is None or v == "" else v


PERESVET_BASE_URL = _env("PERESVET_BASE_URL", "http://one_app:8000").rstrip("/")
PERESVET_TIMEOUT_SECONDS = float(_env("PERESVET_TIMEOUT_SECONDS", "15"))
PERESVET_BEARER_TOKEN = _env("PERESVET_BEARER_TOKEN", "")

def _env_bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None or v == "":
        return default
    x = v.strip().lower()
    if x in {"1", "true", "yes", "on"}:
        return True
    if x in {"0", "false", "no", "off"}:
        return False
    return default

# v2 MCP tools are optional
_mcp_enable_v2_raw = os.getenv("MCP_PERESVET_ENABLE_V2")
if _mcp_enable_v2_raw is None or _mcp_enable_v2_raw.strip() == "":
    ENABLE_V2 = _env_bool("PRS_ENABLE_V2", False)
else:
    ENABLE_V2 = _env_bool("MCP_PERESVET_ENABLE_V2", False)

def _normalize_transport(v: str) -> str:
    """
    Normalize MCP transport names across client/server ecosystems.

    Notes:
    - Many modern MCP clients expect Streamable HTTP (POST to `/mcp`).
    - Some configs use `streamable_http` / `streamable-http` naming.
    """
    x = (v or "").strip().lower()
    if x in {"", "default"}:
        return "http"
    if x in {"stdio"}:
        return "stdio"
    if x in {"sse"}:
        return "sse"
    if x in {"http", "streamable_http", "streamable-http", "streamablehttp"}:
        return "http"
    return x


MCP_TRANSPORT = _normalize_transport(_env("MCP_PERESVET_TRANSPORT", "http"))
MCP_HOST = _env("MCP_PERESVET_HOST", "0.0.0.0")
MCP_PORT = int(_env("MCP_PERESVET_PORT", "8000"))


mcp = FastMCP(name="Peresvet")


async def _request(
    method: str,
    path: str,
    *,
    params: Mapping[str, str] | Sequence[Tuple[str, str]] | None = None,
    json_body: Any | None = None,
) -> dict[str, Any]:
    url = f"{PERESVET_BASE_URL}{path}"
    timeout = aiohttp.ClientTimeout(total=PERESVET_TIMEOUT_SECONDS)
    headers = auth_headers(PERESVET_BEARER_TOKEN)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.request(
            method, url, params=params, json=json_body, headers=headers or None
        ) as resp:
            text = await resp.text()
            try:
                payload = json.loads(text) if text else None
            except Exception:
                payload = text
            ok = 200 <= resp.status < 300
            return {
                "ok": ok,
                "status": resp.status,
                "url": str(resp.url),
                "data": payload,
            }


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> PlainTextResponse:
    return PlainTextResponse("OK")


@mcp.custom_route("/config", methods=["GET"])
async def config(_: Request) -> JSONResponse:
    return JSONResponse(
        {
            "peresvet_base_url": PERESVET_BASE_URL,
            "timeout_seconds": PERESVET_TIMEOUT_SECONDS,
            "transport": MCP_TRANSPORT,
            "host": MCP_HOST,
            "port": MCP_PORT,
            "enable_v2": ENABLE_V2,
            "auth_configured": bool(PERESVET_BEARER_TOKEN.strip()),
        }
    )


@mcp.tool
async def peresvet_openapi() -> dict[str, Any]:
    """Fetch Peresvet OpenAPI schema (`/openapi.json`).

    Запрос: GET /openapi.json без тела.
    Note: this endpoint may return 500 in some deployments; it is not required for CRUD tools.
    """
    return await _request("GET", "/openapi.json")


async def _find_child_by_cn(entity: Literal["objects", "tags"], *, parent_id: str, cn: str) -> str | None:
    """Find a direct child by `cn` under a given parent id. Returns node id or None."""
    params = [
        ("base", parent_id),
        ("scope", "1"),
        ("filter", json.dumps({"cn": [cn]}, ensure_ascii=False)),
        ("attributes", "cn"),
    ]
    resp = await _request("GET", f"/v1/{entity}/", params=params)
    if not resp.get("ok"):
        return None
    data = resp.get("data")
    if not isinstance(data, dict):
        return None
    items = data.get("data")
    if not isinstance(items, list) or not items:
        return None
    first = items[0]
    if isinstance(first, dict) and isinstance(first.get("id"), str):
        return first["id"]
    return None


def _response_items(resp: dict[str, Any]) -> list[dict[str, Any]]:
    data = resp.get("data")
    if isinstance(data, dict) and isinstance(data.get("data"), list):
        return [item for item in data["data"] if isinstance(item, dict)]
    return []


async def _resolve_datastorage_id(data_storage_id: str | None) -> tuple[str | None, dict[str, Any] | None]:
    if isinstance(data_storage_id, str) and data_storage_id.strip():
        return data_storage_id.strip(), None
    resp = await _request(
        "GET",
        "/v1/dataStorages/",
        params=[
            ("scope", "2"),
            ("attributes", "cn"),
            ("attributes", "prsDefault"),
        ],
    )
    if not resp.get("ok"):
        return None, resp
    return default_datastorage_id(_response_items(resp)), resp


async def _link_tags_to_datastorage(
    tag_ids: list[str],
    data_storage_id: str | None = None,
) -> dict[str, Any]:
    """Привязать теги одним PUT. Уже привязанные пропускаются: повтор стирает историю."""
    unique: list[str] = []
    seen: set[str] = set()
    for tag_id in tag_ids:
        if not isinstance(tag_id, str):
            continue
        cleaned = tag_id.strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        unique.append(cleaned)
    if not unique:
        return {
            "ok": False,
            "error": "Список tag_ids пуст.",
            "linked": [],
            "already_linked": [],
        }

    storage_id, lookup = await _resolve_datastorage_id(data_storage_id)
    if not storage_id:
        message = (
            "Хранилище не найдено."
            if data_storage_id
            else "Нет хранилища данных по умолчанию (атрибут prsDefault=true)."
        )
        return {
            "ok": False,
            "error": message,
            "data_storage_id": None,
            "linked": [],
            "already_linked": [],
            "lookup": lookup,
        }

    listed = await _request(
        "GET",
        "/v1/dataStorages/",
        params=[
            ("id", storage_id),
            ("getLinkedTags", "true"),
            ("attributes", "cn"),
        ],
    )
    if not listed.get("ok"):
        return {
            "ok": False,
            "error": (
                "Не удалось прочитать привязки хранилища. "
                "Повторная привязка не отправлена: она стёрла бы историю уже привязанных тегов."
            ),
            "data_storage_id": storage_id,
            "linked": [],
            "already_linked": [],
            "lookup": listed,
        }
    items = _response_items(listed)
    already = linked_tag_ids_from_storage(items[0]) if items else set()
    pending = [tag_id for tag_id in unique if tag_id not in already]
    already_linked = [tag_id for tag_id in unique if tag_id in already]
    if not pending:
        return {
            "ok": True,
            "data_storage_id": storage_id,
            "linked": [],
            "already_linked": already_linked,
        }
    resp = await _request(
        "PUT",
        "/v1/dataStorages/",
        json_body=datastorage_link_body(storage_id, pending),
    )
    result: dict[str, Any] = {
        "ok": bool(resp.get("ok")),
        "status": resp.get("status"),
        "data_storage_id": storage_id,
        "linked": pending if resp.get("ok") else [],
        "already_linked": already_linked,
        "data": resp.get("data"),
    }
    if not resp.get("ok"):
        result["error"] = "Привязка к хранилищу не выполнена."
    return result


@mcp.tool
async def peresvet_objects_list(
    *,
    base: str | None = None,
    scope: int = 1,
    attributes: list[str] | None = None,
    filter: dict[str, list[Any]] | None = None,
    hierarchy: bool = False,
    get_parent: bool = False,
) -> dict[str, Any]:
    """List objects from Peresvet hierarchy.

    Запрос: GET /v1/objects/?base=<uuid|objects|prs>&scope=0|1|2&hierarchy=false&getParent=false&filter={"cn":["Имя"]}&attributes=cn
    Тела нет. Значения атрибутов в ответе — списки строк.

    Key hierarchy concepts in Peresvet:
    - `base`: id (UUID) or DN of the *base node* where search starts. If omitted, search starts from root.
    - `scope`:
      - 0: only the `base` node
      - 1: direct children of `base` (default)
      - 2: whole subtree from `base`
    - `hierarchy=true`: return nodes with nested `children` in response (when supported by backend).
    - `get_parent=true`: include `parentId` in each node.
    """
    params: list[tuple[str, str]] = [
        ("scope", str(scope)),
        ("hierarchy", bool_str(hierarchy)),
        ("getParent", bool_str(get_parent)),
    ]
    if base is not None:
        params.append(("base", base))
    if filter is not None:
        params.append(("filter", json.dumps(filter, ensure_ascii=False)))
    if attributes is not None:
        add_list(params, "attributes", attributes)
    return await _request("GET", "/v1/objects/", params=params)

@mcp.tool
async def peresvet_objects_tree(*, base: str | None = None) -> dict[str, Any]:
    """Get objects as a tree (nested `children`).

    Запрос: GET /v1/objects/?scope=2&hierarchy=true&getParent=true&base=<uuid|нет>
    Equivalent to `peresvet_objects_list(scope=2, hierarchy=True, get_parent=True)`.
    """
    return await peresvet_objects_list(base=base, scope=2, hierarchy=True, get_parent=True)


@mcp.tool
async def peresvet_object_create(
    *,
    cn: Annotated[str, Field(description="Имя объекта. Уникально среди соседей одного родителя.")],
    parent_id: Annotated[str | None, Field(description="UUID родителя: объект или папка prsFolder. Пусто — корень ветки objects. Дерево из нескольких уровней — peresvet_apply_hierarchy.")] = None,
    description: Annotated[str | None, Field(description="Описание объекта.")] = None,
    prs_active: Annotated[bool | None, Field(description="Атрибут prsActive. false выключает объект.")] = None,
    prs_index: Annotated[int | None, Field(description="Атрибут prsIndex. Порядок среди соседей.")] = None,
    prs_default: Annotated[bool | None, Field(description="Атрибут prsDefault. Узел по умолчанию среди соседей.")] = None,
    attrs: Annotated[dict[str, Any] | None, Field(description="Прочие атрибуты, например prsJsonConfigString.")] = None,
) -> dict[str, Any]:
    """Создать один объект. POST /v1/objects/.

    Тело: {"parentId": "<uuid, нет — корень objects>", "attributes": {"cn": "Имя", "description": "...", "prsActive": true, "prsIndex": 0, "prsDefault": false}}
    Вложенные объекты этим вызовом не создаются: у каждого свой parent_id.
    Дерево любой глубины — один вызов peresvet_apply_hierarchy.
    Изменить поля — peresvet_node_update. Перенести поддерево — peresvet_node_move.
    Копировать поддерево — peresvet_node_copy. Удалить поддерево — peresvet_node_delete.
    Прочитать — peresvet_node_read.
    """
    attributes: dict[str, Any] = {"cn": cn}
    if description is not None:
        attributes["description"] = description
    if prs_active is not None:
        attributes["prsActive"] = prs_active
    if prs_index is not None:
        attributes["prsIndex"] = prs_index
    if prs_default is not None:
        attributes["prsDefault"] = prs_default
    if attrs:
        attributes.update(attrs)
    payload: dict[str, Any] = {"attributes": attributes}
    if parent_id is not None:
        payload["parentId"] = parent_id
    return await _request("POST", "/v1/objects/", json_body=payload)

@mcp.tool
async def peresvet_object_get_child_id(*, parent_id: str, cn: str) -> dict[str, Any]:
    """Get child object id by name under `parent_id` (scope=1).

    Запрос: GET /v1/objects/?base=<parent uuid>&scope=1&filter={"cn":["<cn>"]}&attributes=cn
    Useful for building hierarchies: find parent's children by `cn` before creating.
    """
    found = await _find_child_by_cn("objects", parent_id=parent_id, cn=cn)
    return {"ok": True, "status": 200, "url": "", "data": {"id": found}}


@mcp.tool
async def peresvet_tag_get_child_id(*, parent_id: str, cn: str) -> dict[str, Any]:
    """Get child tag id by name under `parent_id` (scope=1).

    Запрос: GET /v1/tags/?base=<parent uuid>&scope=1&filter={"cn":["<cn>"]}&attributes=cn
    """
    found = await _find_child_by_cn("tags", parent_id=parent_id, cn=cn)
    return {"ok": True, "status": 200, "url": "", "data": {"id": found}}


@mcp.tool
async def peresvet_tags_list(
    *,
    base: str | None = None,
    scope: int = 1,
    attributes: list[str] | None = None,
    filter: dict[str, list[Any]] | None = None,
    hierarchy: bool = False,
    get_parent: bool = False,
) -> dict[str, Any]:
    """List tags from Peresvet hierarchy.

    Запрос: GET /v1/tags/?base=<uuid|tags|prs>&scope=0|1|2&hierarchy=false&getParent=false&filter={"cn":["Имя"]}&attributes=cn&attributes=prsValueTypeCode
    Same query semantics as `peresvet_objects_list`, but for tags.
    """
    params: list[tuple[str, str]] = [
        ("scope", str(scope)),
        ("hierarchy", bool_str(hierarchy)),
        ("getParent", bool_str(get_parent)),
    ]
    if base is not None:
        params.append(("base", base))
    if filter is not None:
        params.append(("filter", json.dumps(filter, ensure_ascii=False)))
    if attributes is not None:
        add_list(params, "attributes", attributes)
    return await _request("GET", "/v1/tags/", params=params)

@mcp.tool
async def peresvet_tags_tree(*, base: str | None = None) -> dict[str, Any]:
    """Get tags as a tree (nested `children`).

    Запрос: GET /v1/tags/?scope=2&hierarchy=true&getParent=true
    """
    return await peresvet_tags_list(base=base, scope=2, hierarchy=True, get_parent=True)


@mcp.tool
async def peresvet_tag_create(
    *,
    cn: Annotated[str, Field(description="Имя тега. Уникально среди тегов этого родителя.")],
    parent_id: Annotated[str, Field(description="UUID объекта или папки prsFolder, куда кладётся тег.")],
    description: Annotated[str | None, Field(description="Описание тега.")] = None,
    value_type_code: Annotated[int, Field(description="Тип значения, prsValueTypeCode. 0 целое, 1 вещественное, 2 строка, 3 дискретное, 4 json, 5 таблица, 6 видеопоток.")] = 1,
    default_value: Annotated[Any | None, Field(description="Начальное значение, prsDefaultValue.")] = None,
    measure_units: Annotated[str | None, Field(description="Единицы измерения, prsMeasureUnits. Пример: rpm.")] = None,
    max_line_dev: Annotated[float | None, Field(description="Значимое отклонение, prsMaxLineDev. Атрибута prsDeviation нет.")] = None,
    prs_step: Annotated[bool | None, Field(description="Шаговый тег, prsStep.")] = None,
    prs_update: Annotated[bool | None, Field(description="prsUpdate. true — точка с той же меткой времени заменяет старую.")] = None,
    prs_active: Annotated[bool | None, Field(description="prsActive. false — тег не читается и не пишется.")] = None,
    link_to_default_storage: Annotated[bool, Field(description="После создания привязать тег к хранилищу с prsDefault=true. Без привязки история не пишется.")] = False,
    data_storage_id: Annotated[str | None, Field(description="UUID хранилища вместо хранилища по умолчанию.")] = None,
    attrs: Annotated[dict[str, Any] | None, Field(description="Прочие атрибуты. Отклонение сюда не класть: есть max_line_dev.")] = None,
) -> dict[str, Any]:
    """Создать один тег. POST /v1/tags/. Без привязки к хранилищу история не пишется.

    Тело: {"parentId": "<uuid объекта>", "attributes": {"cn": "Имя", "prsValueTypeCode": 1, "prsMeasureUnits": "rpm", "prsMaxLineDev": 0.1, "prsDefaultValue": null, "prsStep": false, "prsUpdate": true, "prsActive": true, "description": "..."}}
    prsValueTypeCode: 0 целое, 1 вещественное, 2 строка, 3 дискретное, 4 json, 5 таблица, 6 видео.
    Значимое отклонение — prsMaxLineDev, не prsDeviation.

    Тип — value_type_code: 0 целое, 1 вещественное, 2 строка, 3 дискретное, 4 json, 5 таблица, 6 видео.
    Единицы — measure_units (атрибут prsMeasureUnits), например rpm.
    Значимое отклонение — max_line_dev (атрибут prsMaxLineDev). Атрибута prsDeviation нет:
    если он всё же передан в attrs, число переносится в prsMaxLineDev, в ответе будет warnings.
    link_to_default_storage=true привязывает тег к хранилищу с prsDefault=true.
    Если storage_link не удался, тег уже есть в data.id: привяжите этот id, не создавайте тег снова.
    Дерево объектов с тегами на любом уровне — peresvet_apply_hierarchy, не серия отдельных вызовов.
    """
    attributes, warnings = tag_attributes(
        cn=cn,
        value_type_code=value_type_code,
        description=description,
        default_value=default_value,
        measure_units=measure_units,
        max_line_dev=max_line_dev,
        prs_step=prs_step,
        prs_update=prs_update,
        prs_active=prs_active,
        attrs=attrs,
    )
    payload: dict[str, Any] = {"parentId": parent_id, "attributes": attributes}
    result = await _request("POST", "/v1/tags/", json_body=payload)
    if warnings:
        result["warnings"] = warnings
    if link_to_default_storage or data_storage_id:
        tag_id = extract_created_id(result)
        if not tag_id:
            result["storage_link"] = {
                "ok": False,
                "error": "Тег не создан, привязка не отправлена.",
                "linked": [],
                "already_linked": [],
            }
        else:
            result["storage_link"] = await _link_tags_to_datastorage([tag_id], data_storage_id)
            if not result["storage_link"].get("ok"):
                result.setdefault("warnings", []).append(
                    "Тег создан, но не привязан к хранилищу. "
                    f"Вызовите peresvet_tags_link_datastorage с id {tag_id}. Не создавайте тег повторно."
                )
    return result


@mcp.tool
async def peresvet_apply_hierarchy(
    *,
    root_parent_id: Annotated[str, Field(description="UUID объекта или папки, внутри которой создаётся дерево. Корень ветки объектов — не передаётся именем: нужен id.")],
    tree: Annotated[list[dict[str, Any]], Field(description="Дерево объектов любой глубины, обычный список словарей без вложенной JSON-схемы. children — вложенные объекты того же вида, tags — теги этого объекта. У тега: cn, value_type_code (0 целое, 1 вещественное), measure_units, max_line_dev — значимое отклонение (prsMaxLineDev, не prsDeviation).")],
    idempotent: Annotated[bool, Field(description="true — узел с тем же именем у того же родителя не создаётся снова. Заданные единицы и значимое отклонение дописываются.")] = True,
    continue_on_error: Annotated[bool, Field(description="true — ошибка одного узла не останавливает остальные.")] = True,
    link_to_default_storage: Annotated[bool, Field(description="true (по умолчанию) — все теги дерева одним запросом привязываются к хранилищу с prsDefault=true. Без привязки история не пишется. Уже привязанные пропускаются: повтор стёр бы историю.")] = True,
    data_storage_id: Annotated[str | None, Field(description="UUID другого хранилища вместо хранилища по умолчанию.")] = None,
) -> dict[str, Any]:
    """Создать дерево объектов любой глубины и их теги одним вызовом.

    Тело инструмента — список узлов, не один HTTP-запрос. Узел: {"cn", "description"?, "attrs"?, "tags": [{cn, value_type_code, measure_units, max_line_dev}], "children": [<тот же вид>]}.
    Каждый объект уходит как POST /v1/objects/, каждый тег как POST /v1/tags/ с телом peresvet_tag_create. Привязка — один PUT /v1/dataStorages/ {"id", "linkedTags": [{"tagId"}]}.

    У каждого объекта свои children (вложенные объекты) и свои tags.
    Теги можно повесить на объект любого уровня. Пример:

    tree = [{"cn": "Площадка", "tags": [
        {"cn": "Температура", "value_type_code": 1, "measure_units": "°C", "max_line_dev": 0.1}
      ], "children": [{"cn": "Установка", "children": [{"cn": "Насос", "tags": [
        {"cn": "Давление", "value_type_code": 1, "measure_units": "bar", "max_line_dev": 0.1},
        {"cn": "Состояние", "value_type_code": 0}
      ]}]}]}]

    value_type_code: 0 целое, 1 вещественное, 2 строка, 3 дискретное, 4 json, 5 таблица, 6 видео.
    max_line_dev — значимое отклонение, атрибут prsMaxLineDev. Атрибута prsDeviation нет.
    link_to_default_storage по умолчанию true.
    idempotent=true повторяет вызов без дублей и дописывает отклонение, если его не было.
    """

    try:
        tree = [coerce_hierarchy_node(node) for node in tree]
    except ValidationError as ex:
        return {
            "ok": False,
            "status": 422,
            "url": "",
            "data": {"errors": [{"error": str(ex)}], "created_objects": [], "created_tags": [], "reused": []},
        }

    created_objects: list[dict[str, Any]] = []
    created_tags: list[dict[str, Any]] = []
    reused: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    warnings: list[str] = []
    tag_ids: list[str] = []

    async def _apply_tag(tag: Any, obj_id: str, tag_path: str) -> None:
        if not isinstance(tag, dict):
            errors.append({"kind": "tag", "path": tag_path, "error": "tag must be an object"})
            return
        tcn = tag.get("cn")
        if not isinstance(tcn, str) or not tcn.strip():
            errors.append({"kind": "tag", "path": tag_path, "error": "tag.cn is required"})
            return
        raw_type = tag.get("value_type_code", 1)
        try:
            value_type_code = int(raw_type)
        except (TypeError, ValueError):
            errors.append({"kind": "tag", "path": tag_path, "error": "tag.value_type_code must be an int"})
            return
        attrs = tag.get("attrs") if isinstance(tag.get("attrs"), dict) else None
        tag_id: str | None = None
        if idempotent:
            tag_id = await _find_child_by_cn("tags", parent_id=obj_id, cn=tcn)
        if tag_id:
            reused.append({"kind": "tag", "path": tag_path, "id": tag_id, "cn": tcn, "parent_id": obj_id})
            patch, attr_warnings = tag_update_attributes(
                measure_units=tag.get("measure_units"),
                max_line_dev=tag.get("max_line_dev"),
                prs_step=tag.get("prs_step"),
                prs_update=tag.get("prs_update"),
                attrs=attrs,
            )
            warnings.extend(f"{tag_path}: {item}" for item in attr_warnings)
            if patch:
                resp = await _request(
                    "PUT",
                    "/v1/tags/",
                    json_body={"id": tag_id, "attributes": patch},
                )
                if not resp.get("ok"):
                    errors.append({"kind": "tag", "path": tag_path, "cn": tcn, "parent_id": obj_id, "resp": resp})
                    if not continue_on_error:
                        return
        else:
            attributes, attr_warnings = tag_attributes(
                cn=tcn,
                value_type_code=value_type_code,
                description=tag.get("description"),
                default_value=tag.get("default_value"),
                measure_units=tag.get("measure_units"),
                max_line_dev=tag.get("max_line_dev"),
                prs_step=tag.get("prs_step"),
                prs_update=tag.get("prs_update"),
                attrs=attrs,
            )
            warnings.extend(f"{tag_path}: {item}" for item in attr_warnings)
            resp = await _request(
                "POST",
                "/v1/tags/",
                json_body={"parentId": obj_id, "attributes": attributes},
            )
            tag_id = extract_created_id(resp)
            if not tag_id:
                errors.append({"kind": "tag", "path": tag_path, "cn": tcn, "parent_id": obj_id, "resp": resp})
                return
            created_tags.append({"path": tag_path, "id": tag_id, "cn": tcn, "parent_id": obj_id})
        tag_ids.append(tag_id)

    async def _apply_object_node(node: dict[str, Any], parent_id: str, path: str) -> str | None:
        cn = node.get("cn")
        if not isinstance(cn, str) or not cn.strip():
            errors.append({"path": path, "error": "object.cn is required"})
            return None

        obj_id: str | None = None
        if idempotent:
            obj_id = await _find_child_by_cn("objects", parent_id=parent_id, cn=cn)
            if obj_id:
                reused.append({"kind": "object", "path": path, "id": obj_id, "cn": cn, "parent_id": parent_id})

        if not obj_id:
            resp = await peresvet_object_create(
                cn=cn,
                parent_id=parent_id,
                description=node.get("description"),
                attrs=node.get("attrs") if isinstance(node.get("attrs"), dict) else None,
            )
            obj_id = extract_created_id(resp)
            if not obj_id:
                errors.append({"kind": "object", "path": path, "cn": cn, "parent_id": parent_id, "resp": resp})
                return None
            created_objects.append({"path": path, "id": obj_id, "cn": cn, "parent_id": parent_id})

        tags = list(enumerate(node.get("tags") or []))

        async def _one_tag(index: int, tag: Any) -> None:
            await _apply_tag(tag, obj_id, f"{path}.tags[{index}]")

        if continue_on_error:
            if tags:
                await asyncio.gather(*(_one_tag(index, tag) for index, tag in tags))
        else:
            for index, tag in tags:
                before = len(errors)
                await _one_tag(index, tag)
                if len(errors) > before:
                    return obj_id

        children = list(enumerate(node.get("children") or []))

        async def _one_child(index: int, child: Any) -> str | None:
            if not isinstance(child, dict):
                errors.append({
                    "kind": "object",
                    "path": f"{path}.children[{index}]",
                    "error": "child must be an object",
                })
                return None
            return await _apply_object_node(child, obj_id, f"{path}.children[{index}]")

        if continue_on_error:
            if children:
                await asyncio.gather(*(_one_child(index, child) for index, child in children))
        else:
            for index, child in children:
                child_id = await _one_child(index, child)
                if child_id is None:
                    return obj_id

        return obj_id

    async def _one_root(index: int, node: Any) -> None:
        if not isinstance(node, dict):
            errors.append({"kind": "object", "path": f"tree[{index}]", "error": "node must be an object"})
            return
        await _apply_object_node(node, root_parent_id, f"tree[{index}]")

    if continue_on_error:
        if tree:
            await asyncio.gather(*(_one_root(index, node) for index, node in enumerate(tree)))
    else:
        for index, node in enumerate(tree):
            await _one_root(index, node)
            if errors:
                break

    storage_link = None
    if (link_to_default_storage or data_storage_id) and tag_ids:
        storage_link = await _link_tags_to_datastorage(tag_ids, data_storage_id)
        if not storage_link.get("ok"):
            errors.append({
                "kind": "storage_link",
                "error": storage_link.get("error"),
                "detail": storage_link,
            })

    ok = len(errors) == 0
    return {
        "ok": ok,
        "status": 200 if ok else 207,
        "url": "",
        "data": {
            "created_objects": created_objects,
            "created_tags": created_tags,
            "reused": reused,
            "errors": errors,
            "warnings": warnings,
            "storage_link": storage_link,
        },
    }


@mcp.tool
async def peresvet_tags_link_datastorage(
    *,
    tag_ids: list[str],
    data_storage_id: str | None = None,
) -> dict[str, Any]:
    """Link tags to one data storage in a single request.

    Тело: PUT /v1/dataStorages/ {"id": "<uuid хранилища>", "linkedTags": [{"tagId": "<uuid тега>"}]}
    Без data_storage_id id — хранилище с prsDefault=true. Уже привязанные теги в linkedTags не попадают.

    Creating a tag does not store history. Call this once with every tag id
    that must be stored. Omit `data_storage_id` to use the default storage
    (`prsDefault=true`).

    Tags already linked to that storage are skipped. Linking a tag again
    recreates its PostgreSQL table and erases history, so do not retry with
    ids that are already in `already_linked`.
    """
    link = await _link_tags_to_datastorage(tag_ids, data_storage_id)
    return {
        "ok": bool(link.get("ok")),
        "status": link.get("status") or (200 if link.get("ok") else 404),
        "url": "",
        "data": link,
    }


_COPY_ENTITIES = frozenset({"objects", "tags", "alerts", "methods", "connectors"})


@mcp.tool
async def peresvet_node_read(
    entity: Annotated[CrudEntity, Field(description="Ветка: objects, tags, alerts, methods, connectors, schedules, dataStorages.")],
    *,
    id: Annotated[str | list[str] | None, Field(description="UUID узла или список. Если задан, base, scope и filter не применяются.")] = None,
    base: Annotated[str | None, Field(description="Откуда искать: UUID, prs (вся модель) или корень ветки objects, tags, connectors, schedules, dataStorages, methods.")] = None,
    scope: Annotated[int, Field(description="0 — сам base, 1 — прямые потомки, 2 — всё поддерево. Узел внутри папки виден родителю папки только при scope=2.")] = 1,
    filter: Annotated[dict[str, list[Any]] | None, Field(description="Отбор: {атрибут: [значения]}. Значения одного атрибута — ИЛИ, разные атрибуты — И. Звёздочка в значении заменяет любые символы: {\"cn\": [\"Насос*\"]}.")] = None,
    attributes: Annotated[list[str] | None, Field(description="Какие атрибуты вернуть. По умолчанию платформа отдаёт cn. * — все. Значения приходят списками строк, как в LDAP: prsActive это [\"TRUE\"], prsValueTypeCode это [\"1\"]. Нет атрибута — [null].")] = None,
    hierarchy: Annotated[bool, Field(description="Вместе со scope=2 вернуть дерево: у узла есть children.")] = False,
    get_parent: Annotated[bool, Field(description="Добавить каждому узлу parentId. У корня ветки parentId равен null.")] = False,
    deref: Annotated[bool, Field(description="Раскрывать LDAP-ссылки. Обычно true.")] = True,
    get_linked_tags: Annotated[bool | None, Field(description="Для dataStorages: вернуть привязанные теги.")] = None,
    get_linked_alerts: Annotated[bool | None, Field(description="Для dataStorages: вернуть привязанные тревоги.")] = None,
) -> dict[str, Any]:
    """Прочитать узлы ветки. GET /v1/<entity>/.

    Запрос: GET /v1/<entity>/?id=<uuid>&base=<uuid|objects|tags|prs>&scope=0|1|2&filter={"cn":["Имя"]}&attributes=cn&hierarchy=false&getParent=false&deref=true
    Для dataStorages ещё getLinkedTags=true и getLinkedAlerts=true. Тела нет.

    Без параметров — прямые потомки корня этой ветки. Теги объектов так не видны:
    они лежат под объектами. Искать по всей модели: base=prs, scope=2.
    Найти ребёнка по имени: base=<id родителя>, scope=1, filter={\"cn\": [\"Имя\"]}.
    Общие атрибуты: cn, description, prsActive, prsIndex, prsDefault, prsEntityTypeCode, prsJsonConfigString.
    У тега ещё prsValueTypeCode, prsMeasureUnits, prsMaxLineDev (значимое отклонение), prsStep, prsUpdate.
    Создать дерево — peresvet_apply_hierarchy. Изменить — peresvet_node_update.
    Перенести — peresvet_node_move. Копировать — peresvet_node_copy. Удалить — peresvet_node_delete.
    """
    query: dict[str, Any] = {
        "scope": scope,
        "hierarchy": hierarchy,
        "getParent": get_parent,
        "deref": deref,
    }
    if id is not None:
        query["id"] = id
    if base is not None:
        query["base"] = base
    if filter is not None:
        query["filter"] = filter
    if attributes is not None:
        query["attributes"] = attributes
    if get_linked_tags is not None:
        query["getLinkedTags"] = get_linked_tags
    if get_linked_alerts is not None:
        query["getLinkedAlerts"] = get_linked_alerts
    return await _request("GET", f"/v1/{entity}/", params=crud_query_to_params(query))


@mcp.tool
async def peresvet_node_update(
    entity: Annotated[CrudEntity, Field(description="Ветка узла: objects, tags, alerts, methods, connectors, schedules, dataStorages.")],
    node_id: Annotated[str, Field(description="UUID изменяемого узла.")],
    *,
    cn: Annotated[str | None, Field(description="Новое имя. Уникально среди соседей.")] = None,
    description: Annotated[str | None, Field(description="Новое описание.")] = None,
    prs_active: Annotated[bool | None, Field(description="prsActive. false выключает узел. Потомки не меняются.")] = None,
    prs_default: Annotated[bool | None, Field(description="prsDefault. true делает узел узлом по умолчанию. Прежний признак у соседа сам не снимается.")] = None,
    prs_index: Annotated[int | None, Field(description="prsIndex, порядок среди соседей.")] = None,
    prs_entity_type_code: Annotated[int | None, Field(description="prsEntityTypeCode. Смысл зависит от ветки: тип хранилища, тип метода, камера среди коннекторов.")] = None,
    value_type_code: Annotated[int | None, Field(description="Только тег. prsValueTypeCode: 0 целое, 1 вещественное, 2 строка, 3 дискретное, 4 json, 5 таблица, 6 видео.")] = None,
    measure_units: Annotated[str | None, Field(description="Только тег. Единицы, prsMeasureUnits.")] = None,
    max_line_dev: Annotated[float | None, Field(description="Только тег. Значимое отклонение, prsMaxLineDev. Не prsDeviation.")] = None,
    prs_step: Annotated[bool | None, Field(description="Только тег. Шаговый тег, prsStep.")] = None,
    prs_update: Annotated[bool | None, Field(description="Только тег. prsUpdate.")] = None,
    default_value: Annotated[Any | None, Field(description="Только тег. prsDefaultValue.")] = None,
    attrs: Annotated[dict[str, Any] | None, Field(description="Прочие атрибуты, которые нужно записать. Перенос узла — отдельная команда peresvet_node_move.")] = None,
) -> dict[str, Any]:
    """Изменить атрибуты узла. PUT /v1/<entity>/. Передаются только заданные поля.

    Тело: {"id": "<uuid>", "attributes": {"cn": "...", "description": "...", "prsActive": true, "prsDefault": false, "prsIndex": 0, "prsEntityTypeCode": 0, "prsValueTypeCode": 1, "prsMeasureUnits": "rpm", "prsMaxLineDev": 0.1, "prsStep": false, "prsUpdate": true, "prsDefaultValue": null}}
    Поля типа, единиц и prsMaxLineDev только у тега. parentId здесь нет: перенос — peresvet_node_move.

    Перенос к другому родителю здесь не делается: peresvet_node_move.
    Ответ платформы 202. prsActive меняется только у самого узла.
    """
    tag_fields = {
        "value_type_code": value_type_code,
        "measure_units": measure_units,
        "max_line_dev": max_line_dev,
        "prs_step": prs_step,
        "prs_update": prs_update,
        "default_value": default_value,
    }
    if entity != "tags" and any(value is not None for value in tag_fields.values()):
        names = ", ".join(name for name, value in tag_fields.items() if value is not None)
        return {
            "ok": False,
            "status": 422,
            "url": "",
            "data": {"error": f"Поля {names} есть только у тега."},
        }
    body, warnings = node_update_body(
        node_id=node_id,
        cn=cn,
        description=description,
        prs_active=prs_active,
        prs_default=prs_default,
        prs_index=prs_index,
        prs_entity_type_code=prs_entity_type_code,
        value_type_code=value_type_code,
        measure_units=measure_units,
        max_line_dev=max_line_dev,
        prs_step=prs_step,
        prs_update=prs_update,
        default_value=default_value,
        attrs=attrs,
    )
    if set(body) == {"id"}:
        return {
            "ok": False,
            "status": 422,
            "url": "",
            "data": {"error": "Не задано ни одного поля. Для переноса используйте peresvet_node_move."},
        }
    result = await _request("PUT", f"/v1/{entity}/", json_body=body)
    if warnings:
        result["warnings"] = warnings
    return result


@mcp.tool
async def peresvet_node_move(
    entity: Annotated[CrudEntity, Field(description="Ветка узла: objects, tags, alerts, methods, connectors, schedules, dataStorages.")],
    node_id: Annotated[str, Field(description="UUID переносимого узла.")],
    parent_id: Annotated[str, Field(description="Новый родитель: UUID узла или папки, либо короткое имя корня ветки — cn узла прямо под cn=prs. Имена корней задают подключённые сервисы.")],
) -> dict[str, Any]:
    """Перенести узел вместе со всем поддеревом. PUT /v1/<entity>/ с id и parentId.

    Тело: {"id": "<uuid узла>", "parentId": "<uuid нового родителя или короткое имя корня>"}
    Атрибуты в это тело не входят.

    Объект уносит свои теги, тревоги и методы. Тег уносит тревоги и методы.
    Перенос внутрь собственной ветки платформа отклоняет.
    Атрибуты этим вызовом не меняются.
    """
    return await _request(
        "PUT",
        f"/v1/{entity}/",
        json_body={"id": node_id, "parentId": parent_id},
    )


@mcp.tool
async def peresvet_node_copy(
    entity: Annotated[Literal["objects", "tags", "alerts", "methods", "connectors"], Field(description="Что копировать. Расписания и хранилища этой командой не копируются.")],
    source_id: Annotated[str, Field(description="UUID копируемого узла.")],
    parent_id: Annotated[str | None, Field(description="Куда положить копию: UUID родителя или имя корня ветки. Для коннектора не используется.")] = None,
    cn: Annotated[str | None, Field(description="Имя копии. Если такое имя уже есть, платформа добавит «(копия)», «(копия 2)».")] = None,
    attributes: Annotated[dict[str, Any] | None, Field(description="Прочие атрибуты корня копии.")] = None,
    copy_linked_tags: Annotated[bool, Field(description="Только коннектор: копировать привязки тегов. У объекта и тега привязки к хранилищам сохраняются сами, привязки к коннекторам — нет.")] = False,
) -> dict[str, Any]:
    """Скопировать узел вместе со всеми потомками.

    Тело objects/tags/alerts/methods: POST /v1/<entity>/copy {"sourceId": "<uuid>", "parentId": "<uuid|имя корня>", "attributes": {"cn": "имя копии"}}
    Тело коннектора: POST /v1/connectors/ {"sourceId": "<uuid>", "copyLinkedTags": false, "attributes": {"cn": "..."}}
    Отдельного /connectors/copy нет.

    Объекты, теги, тревоги, методы: POST /v1/<entity>/copy.
    Коннектор: POST /v1/connectors/ с sourceId.
    Ссылки внутри копии указывают на новые узлы. Ссылки наружу ветки остаются.
    Копия тега привязана к тем же хранилищам. К коннекторам копия не привязана.
    """
    if entity not in _COPY_ENTITIES:
        return {
            "ok": False,
            "status": 422,
            "url": "",
            "data": {"error": "Копирование есть у objects, tags, alerts, methods и connectors."},
        }
    if entity == "connectors":
        return await _request(
            "POST",
            "/v1/connectors/",
            json_body=copy_payload(
                source_id=source_id,
                cn=cn,
                attributes=attributes,
                extra={"copyLinkedTags": copy_linked_tags},
            ),
        )
    if not parent_id:
        return {
            "ok": False,
            "status": 422,
            "url": "",
            "data": {"error": "Для копирования нужен parent_id."},
        }
    return await _request(
        "POST",
        f"/v1/{entity}/copy",
        json_body=copy_payload(source_id=source_id, parent_id=parent_id, cn=cn, attributes=attributes),
    )


@mcp.tool
async def peresvet_node_delete(
    entity: Annotated[CrudEntity, Field(description="Ветка узла: objects, tags, alerts, methods, connectors, schedules, dataStorages.")],
    node_id: Annotated[str | list[str], Field(description="UUID узла или список. Узел удаляется вместе со всеми потомками: объект уносит теги, тревоги и методы.")],
) -> dict[str, Any]:
    """Удалить узел и всё его поддерево. DELETE /v1/<entity>/. Ответ платформы 202.

    Тело: {"id": ["<uuid>", "<uuid>"]}
    """
    return await _request("DELETE", f"/v1/{entity}/", json_body=node_delete_body(node_id))


@mcp.tool
async def peresvet_crud_read(entity: CrudEntity, query: dict[str, Any] | None = None) -> dict[str, Any]:
    """Низкоуровневое чтение GET /v1/<entity>/.

    Запрос: query — те же ключи, что у peresvet_node_read: id, base, scope, filter, attributes, hierarchy, getParent, deref, getLinkedTags, getLinkedAlerts.
    Предпочтительна peresvet_node_read: там расписаны scope, filter и атрибуты.
    Если query не передан, уходит пустой фильтр.
    """
    q = query or {}
    params = crud_query_to_params(q)
    return await _request("GET", f"/v1/{entity}/", params=params)


@mcp.tool
async def peresvet_crud_create(entity: CrudEntity, payload: dict[str, Any]) -> dict[str, Any]:
    """Низкоуровневое создание POST /v1/<entity>/.

    Тело: {"parentId": "<uuid|нет>", "attributes": {"cn": "...", ...}, "folder": false}
    Для тега в attributes ещё prsValueTypeCode, prsMeasureUnits, prsMaxLineDev. Для тревоги prsJsonConfigString: {"value", "high", "autoAck"}.
    Не выдумывайте ключи: неизвестные поля платформа отбрасывает. Обычное создание — типизированные инструменты.

    Для объектов и тегов используйте peresvet_object_create, peresvet_tag_create
    или peresvet_apply_hierarchy. Значимое отклонение — поле max_line_dev
    (атрибут prsMaxLineDev). Атрибута prsDeviation нет.
    Изменение, перенос, копирование и удаление — peresvet_node_update,
    peresvet_node_move, peresvet_node_copy, peresvet_node_delete.
    """
    return await _request("POST", f"/v1/{entity}/", json_body=payload)


@mcp.tool
async def peresvet_crud_update(entity: CrudEntity, payload: dict[str, Any]) -> dict[str, Any]:
    """Низкоуровневое изменение PUT /v1/<entity>/.

    Тело: {"id": "<uuid>", "attributes": {только меняемые поля}, "parentId": "<новый родитель, если перенос>"}
    Для dataStorages привязка тегов: "linkedTags": [{"tagId": "<uuid>"}], снятие: "unlinkTags": ["<uuid>"].
    Для connectors то же linkedTags/unlinkTags, у привязки attributes.prsJsonConfigString.

    Обычное изменение полей — peresvet_node_update.
    Перенос поддерева — peresvet_node_move: в теле id и parentId.
    """
    return await _request("PUT", f"/v1/{entity}/", json_body=payload)


@mcp.tool
async def peresvet_crud_delete(entity: CrudEntity, payload: dict[str, Any]) -> dict[str, Any]:
    """Низкоуровневое удаление DELETE /v1/<entity>/. Обычное удаление — peresvet_node_delete.

    Тело: {"id": "<uuid>"} или {"id": ["<uuid>", "<uuid>"]}
    """
    return await _request("DELETE", f"/v1/{entity}/", json_body=payload)


@mcp.tool
async def peresvet_method_create(
    *,
    parent_id: str,
    method_address: str,
    cn: str | None = None,
    description: str | None = None,
    entity_type_code: int = 0,
    initiated_by: str | list[str] | None = None,
    alert_events: dict[str, list[str]] | None = None,
    parameters: list[dict[str, Any]] | None = None,
    attrs: dict[str, Any] | None = None,
    catalog_method_id: str | None = None,
) -> dict[str, Any]:
    """Create a Peresvet method under a tag, an alert, or the method catalog.

    Тело: POST /v1/methods/ {"parentId": "<uuid тега, тревоги или папки каталога>", "attributes": {"cn": "...", "prsMethodAddress": "pkg.fn", "prsEntityTypeCode": 0, "description": "...", "prsCatalogMethodId": "<uuid|нет>"}, "initiatedBy": ["<uuid>"], "alertEvents": {"<alert uuid>": ["alarm_on", "alarm_off", "alarm_acked"]}, "catalogMethodId": "<uuid|нет>", "parameters": [{"attributes": {"cn": "p", "prsIndex": 0, "prsJsonConfigString": {"routingKey": "...", "message": {}}}}]}
    Wraps `POST /v1/methods/`.

    - `entity_type_code=0`: calculated method. Initiators are tags, schedules and alerts.
      `initiated_by` is their ids and rebuilds the initiator cache; the result is written to the parent tag.
      Each alert has its own initiating events in `alert_events`:
      `{alert_id: ["alarm_on", "alarm_off", "alarm_acked"]}` —
      activation, clear and acknowledgement. An alert missing from `alert_events`
      starts the method only on `alarm_on`. An empty list is rejected.
      Tags and schedules have no event choice. The alert body stays `{"alertId","x"}`.
    - `entity_type_code=1`: read method. Subscribes to `prsTag.app.data_get.<tag>`
      and its return value is the tag value. A storage link on the same tag
      answers the same message; the platform keeps the first reply.
    - `entity_type_code=2`: write method. Subscribes to `prsTag.app.data_set.<tag>`,
      receives the written points as the last call argument and replies with
      empty success. A storage link answers the same message; the first reply wins.
    - `entity_type_code=3`: action on read. The method runs on `data_get` and
      publishes no reply, so it does not race with storage or a type `1` method.
    - `entity_type_code=4`: action on write. The method runs on `data_set` with
      the written points last and publishes no reply. With a storage link the
      storage's reply is kept. With neither storage nor a type `2` method the
      methods service still acks the write with empty success.
    - Codes `1`–`4` do not build the initiator cache. `initiated_by` applies to code `0`.
    - A catalog definition must stay code `0`. Codes `1`–`4` belong on a tag or alert instance.
    - `catalog_method_id`: optional catalog method. The service copies its `prsMethodAddress`
      and expects parameter bindings (`tag`, `literal` or `constant`) instead of `routingKey`.
    - `parameters[].config` / `parameters[].prsJsonConfigString` supports:
      `routingKey` + `message` + optional `responseJsonata`, `clientJsonata`,
      `request` (GET /v1/data body, optional `responseJsonata` beside it), or a catalog binding.
    """
    attributes: dict[str, Any] = {
        "prsMethodAddress": method_address,
        "prsEntityTypeCode": entity_type_code,
    }
    if catalog_method_id:
        attributes["prsCatalogMethodId"] = catalog_method_id
    if cn is not None:
        attributes["cn"] = cn
    if description is not None:
        attributes["description"] = description
    if attrs:
        attributes.update(attrs)
    payload: dict[str, Any] = {
        "parentId": parent_id,
        "attributes": attributes,
    }
    if catalog_method_id:
        payload["catalogMethodId"] = catalog_method_id
    if initiated_by is not None:
        payload["initiatedBy"] = initiated_by
    if alert_events is not None:
        payload["alertEvents"] = alert_events
    if parameters is not None:
        payload["parameters"] = [method_parameter_payload(p) for p in parameters]
    return await _request("POST", "/v1/methods/", json_body=payload)


@mcp.tool
async def peresvet_virtual_method_create(
    *,
    tag_id: str,
    method_address: str,
    cn: str | None = None,
    description: str | None = None,
    parameters: list[dict[str, Any]] | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a virtual method (`prsEntityTypeCode=1`) for a tag.

    Тело: то же, что peresvet_method_create, с attributes.prsEntityTypeCode=1 и parentId=tag_id. initiatedBy нет.

    The method is executed when `peresvet_data_get` reads `tag_id`. Its return
    value becomes the tag value at the request `finish` timestamp.

    Use `parameters[].config.clientJsonata` to pass data from the user's
    `peresvet_data_get(query=...)` request, including arbitrary top-level keys.
    """
    return await peresvet_method_create(
        parent_id=tag_id,
        method_address=method_address,
        cn=cn,
        description=description,
        entity_type_code=1,
        initiated_by=None,
        parameters=parameters,
        attrs=attrs,
    )


@mcp.tool
async def peresvet_write_method_create(
    *,
    tag_id: str,
    method_address: str,
    cn: str | None = None,
    description: str | None = None,
    parameters: list[dict[str, Any]] | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a write method (`prsEntityTypeCode=2`) for a tag.

    Тело: POST /v1/methods/ как у peresvet_method_create, prsEntityTypeCode=2, parentId=tag_id.

    `peresvet_data_set` publishes `prsTag.app.data_set.<tag_id>` and waits.
    This method receives the written points as the last argument and replies
    with empty success. A storage link on the same tag answers too; the
    platform keeps the first reply.
    """
    return await peresvet_method_create(
        parent_id=tag_id,
        method_address=method_address,
        cn=cn,
        description=description,
        entity_type_code=2,
        initiated_by=None,
        parameters=parameters,
        attrs=attrs,
    )


@mcp.tool
async def peresvet_read_action_create(
    *,
    tag_id: str,
    method_address: str,
    cn: str | None = None,
    description: str | None = None,
    parameters: list[dict[str, Any]] | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create an action-on-read method (`prsEntityTypeCode=3`) for a tag.

    Тело: POST /v1/methods/ как у peresvet_method_create, prsEntityTypeCode=3, parentId=tag_id. Ответа метод не публикует.

    The method runs on every `peresvet_data_get` of `tag_id` and publishes no
    reply. The value still comes from storage or from a read method (code `1`).
    """
    return await peresvet_method_create(
        parent_id=tag_id,
        method_address=method_address,
        cn=cn,
        description=description,
        entity_type_code=3,
        initiated_by=None,
        parameters=parameters,
        attrs=attrs,
    )


@mcp.tool
async def peresvet_write_action_create(
    *,
    tag_id: str,
    method_address: str,
    cn: str | None = None,
    description: str | None = None,
    parameters: list[dict[str, Any]] | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create an action-on-write method (`prsEntityTypeCode=4`) for a tag.

    Тело: POST /v1/methods/ как у peresvet_method_create, prsEntityTypeCode=4, parentId=tag_id. Ответа метод не публикует.

    The method runs on every `peresvet_data_set` of `tag_id`, receives the
    written points as the last argument and publishes no reply. A storage link
    or a write method (code `2`) still provides the reply. Storage together
    with code `2` is a reply race; code `4` does not join it.
    """
    return await peresvet_method_create(
        parent_id=tag_id,
        method_address=method_address,
        cn=cn,
        description=description,
        entity_type_code=4,
        initiated_by=None,
        parameters=parameters,
        attrs=attrs,
    )


@mcp.tool
async def peresvet_method_copy(
    *,
    source_id: str,
    parent_id: str,
    cn: str | None = None,
) -> dict[str, Any]:
    """Скопировать метод к другому тегу или тревоге. POST /v1/methods/copy.

    Тело: {"sourceId": "<uuid>", "parentId": "<uuid тега или тревоги>", "attributes": {"cn": "имя копии"}}

    Общая команда — peresvet_node_copy. cn — имя копии.
    """
    return await _request(
        "POST",
        "/v1/methods/copy",
        json_body=copy_payload(source_id=source_id, parent_id=parent_id, cn=cn),
    )


@mcp.tool
async def peresvet_method_folder_create(
    *,
    cn: str,
    parent_id: str | None = None,
    description: str | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a folder in the shared method catalog.

    Тело: POST /v1/methods/ {"folder": true, "parentId": "<uuid папки|нет — корень methods>", "attributes": {"cn": "...", "description": "..."}}

    `POST /v1/methods/` with `"folder": true`, the same flag as the other entities.

    Omit `parent_id` to create the folder under the catalog root (`cn=methods,cn=prs`).
    Pass another folder id to nest it. Deleting a folder removes nested folders and methods.
    A folder that still has catalog methods referenced by `prsCatalogMethodId` returns 409.
    """
    body = method_folder_payload(
        cn=cn,
        parent_id=parent_id,
        description=description,
        attrs=attrs,
    )
    body["folder"] = True
    return await _request("POST", "/v1/methods/", json_body=body)


@mcp.tool
async def peresvet_method_folders_list(
    *,
    base: str | None = None,
    scope: int = 1,
    folder_id: str | list[str] | None = None,
    attributes: list[str] | None = None,
    filter: dict[str, list[Any]] | None = None,
) -> dict[str, Any]:
    """List method-catalog folders (`prsFolder`).

    Запрос: GET /v1/methods/?base=<uuid|methods>&scope=0|1|2&filter={"objectClass":["prsFolder"], "cn": ["имя"]}

    `GET /v1/methods/` with `objectClass=prsFolder`.

    - `base`: catalog root or a folder id. Search starts at the catalog root when omitted.
    - `scope`: 0 this node, 1 direct children, 2 subtree.
    """
    query: dict[str, Any] = {"scope": scope, "filter": {"objectClass": ["prsFolder"]}}
    if base is not None:
        query["base"] = base
    if folder_id is not None:
        query["id"] = folder_id
    if attributes is not None:
        query["attributes"] = attributes
    if filter is not None:
        merged = dict(query["filter"])
        merged.update(filter)
        query["filter"] = merged
    return await _request(
        "GET",
        "/v1/methods/",
        params=method_folder_query_to_params(query),
    )


@mcp.tool
async def peresvet_method_folder_update(
    *,
    folder_id: str,
    cn: str | None = None,
    description: str | None = None,
    parent_id: str | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Update a method-catalog folder.

    Тело: PUT /v1/methods/ {"id": "<uuid папки>", "parentId": "<новый родитель|нет>", "attributes": {"cn": "...", "description": "..."}}

    `PUT /v1/methods/` with the folder id.
    """
    return await _request(
        "PUT",
        "/v1/methods/",
        json_body=method_folder_payload(
            folder_id=folder_id,
            cn=cn,
            parent_id=parent_id,
            description=description,
            attrs=attrs,
        ),
    )


@mcp.tool
async def peresvet_method_folder_delete(*, folder_id: str | list[str]) -> dict[str, Any]:
    """Delete method-catalog folders and their nested methods.

    Тело: DELETE /v1/methods/ {"id": ["<uuid папки>"]}

    `DELETE /v1/methods/` with the folder id. Returns 409 when a nested catalog
    method is still referenced by a tag or alert instance.
    """
    return await _request(
        "DELETE",
        "/v1/methods/",
        json_body={"id": folder_id},
    )


@mcp.tool
async def peresvet_folder_create(
    *,
    cn: str,
    parent_id: str,
    description: str | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a user folder (`prsFolder`) with the entity create flag.

    Тело: POST /v1/<objects|tags|connectors|schedules|dataStorages>/ {"folder": true, "parentId": "<uuid|нет для корня ветки>", "attributes": {"cn": "...", "description": "..."}}

    `POST /v1/<branch>/` and `"folder": true`. A method-catalog folder uses
    the same flag on `POST /v1/methods/`.

    `parent_id` is a root name (`objects`, `tags`, `connectors`, `schedules`,
    `dataStorages`) or a UUID in that branch. A root name omits `parentId`:
    the folder is created in the service root. The name `methods` is rejected.
    """
    branch = parent_id if parent_id in {
        "objects", "tags", "connectors", "schedules", "dataStorages",
    } else "objects"
    body = user_folder_payload(
        cn=cn,
        parent_id=None if branch == parent_id else parent_id,
        description=description,
        attrs=attrs,
    )
    body["folder"] = True
    return await _request("POST", f"/v1/{branch}/", json_body=body)


@mcp.tool
async def peresvet_folders_list(
    *,
    base: str | None = None,
    scope: int = 1,
    folder_id: str | list[str] | None = None,
    attributes: list[str] | None = None,
    filter: dict[str, list[Any]] | None = None,
    get_parent: bool = False,
) -> dict[str, Any]:
    """List user folders (`prsFolder` only) through the branch entity API.

    Запрос: GET /v1/<ветка>/?base=<uuid|имя корня>&scope=0|1|2&getParent=false&filter={"objectClass":["prsFolder"]}

    `GET /v1/<branch>/` with `objectClass=prsFolder`.

    - `base`: UUID or a root name (`objects`, `tags`, `connectors`, `schedules`, `dataStorages`).
    - `scope`: 0 this node, 1 direct children, 2 subtree.
    """
    query: dict[str, Any] = {
        "scope": scope,
        "getParent": get_parent,
        "filter": {"objectClass": ["prsFolder"]},
    }
    if base is not None:
        query["base"] = base
    if folder_id is not None:
        query["id"] = folder_id
    if attributes is not None:
        query["attributes"] = attributes
    if filter is not None:
        query["filter"] = filter
    branch = base if base in {
        "objects", "tags", "connectors", "schedules", "dataStorages",
    } else "objects"
    return await _request(
        "GET",
        f"/v1/{branch}/",
        params=user_folder_query_to_params(query),
    )


@mcp.tool
async def peresvet_folder_update(
    *,
    folder_id: str,
    cn: str | None = None,
    description: str | None = None,
    parent_id: str | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Rename or move a user folder.

    Тело: PUT /v1/objects/ {"id": "<uuid папки>", "parentId": "<новый родитель|нет>", "attributes": {"cn": "...", "description": "..."}}

    `PUT /v1/objects/` by default. The objects service accepts a folder only
    in the objects branch; pass a folder of another branch through that
    branch's update (`PUT /v1/tags/` and the others) with the folder id.
    Move rejects cycles and a parent in another branch.
    """
    return await _request(
        "PUT",
        "/v1/objects/",
        json_body=user_folder_payload(
            folder_id=folder_id,
            cn=cn,
            parent_id=parent_id,
            description=description,
            attrs=attrs,
        ),
    )


@mcp.tool
async def peresvet_folder_delete(*, folder_id: str | list[str]) -> dict[str, Any]:
    """Delete a user folder after deleting nested entities.

    Тело: DELETE /v1/objects/ {"id": ["<uuid папки>"]}

    `DELETE /v1/objects/` for a folder in the objects branch. Nested tags,
    objects and other entities are deleted through their own APIs, so
    `deleted` events still fire.
    """
    return await _request(
        "DELETE",
        "/v1/objects/",
        json_body={"id": folder_id},
    )


@mcp.tool
async def peresvet_method_description_import(
    *,
    yaml_text: str,
    parent_id: str | None = None,
    probe: bool = False,
) -> dict[str, Any]:
    """Import catalog folders and methods from a YAML description.

    Тело: POST /v1/methods/description {"yaml": "<текст>", "probe": false, "parentId": "<uuid папки|нет для корня methods>"}

    Wraps `POST /v1/methods/description`.

    The document has `folders` and `methods`. Each method needs `address`
    (or `prsMethodAddress`) and parameters with `cn`, `index` and `type`
    (`int`, `float`, `string`, `json`, or codes 1–4). An existing
    `prsMethodAddress` is not created again.

    `parent_id` is a catalog folder. Empty, omitted, or `"methods"` means the catalog root.
    `probe=true` runs a trial call for every method and returns the results in `checks`.
    """
    return await _request(
        "POST",
        "/v1/methods/description",
        json_body=method_description_payload(
            yaml_text=yaml_text,
            parent_id=parent_id,
            probe=probe,
        ),
    )


@mcp.tool
async def peresvet_object_copy(
    *,
    source_id: str,
    parent_id: str,
    cn: str | None = None,
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Скопировать объект со всем поддеревом. POST /v1/objects/copy.

    Тело: {"sourceId": "<uuid>", "parentId": "<uuid|имя корня>", "attributes": {"cn": "имя копии"}}

    Общая команда — peresvet_node_copy. cn — имя копии.
    Ссылки внутри копии переписываются на новые узлы. Привязки к хранилищам
    сохраняются, привязки к коннекторам — нет.
    """
    return await _request(
        "POST",
        "/v1/objects/copy",
        json_body=copy_payload(source_id=source_id, parent_id=parent_id, cn=cn, attributes=attributes),
    )


@mcp.tool
async def peresvet_tag_copy(
    *,
    source_id: str,
    parent_id: str,
    cn: str | None = None,
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Скопировать тег вместе с тревогами и методами. POST /v1/tags/copy.

    Тело: {"sourceId": "<uuid>", "parentId": "<uuid объекта или папки>", "attributes": {"cn": "имя копии"}}

    Общая команда — peresvet_node_copy. cn — имя копии.
    """
    return await _request(
        "POST",
        "/v1/tags/copy",
        json_body=copy_payload(source_id=source_id, parent_id=parent_id, cn=cn, attributes=attributes),
    )


@mcp.tool
async def peresvet_alert_copy(
    *,
    source_id: str,
    parent_id: str,
    cn: str | None = None,
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Скопировать тревогу на другой тег. POST /v1/alerts/copy.

    Тело: {"sourceId": "<uuid>", "parentId": "<uuid тега>", "attributes": {"cn": "имя копии"}}

    Общая команда — peresvet_node_copy. cn — имя копии.
    """
    return await _request(
        "POST",
        "/v1/alerts/copy",
        json_body=copy_payload(source_id=source_id, parent_id=parent_id, cn=cn, attributes=attributes),
    )


@mcp.tool
async def peresvet_alert_create(
    *,
    parent_id: str,
    cn: str | None = None,
    description: str | None = None,
    value: Any = 10,
    high: bool = True,
    auto_ack: bool = True,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create an alert under a tag.

    Тело: POST /v1/alerts/ {"parentId": "<uuid тега>", "attributes": {"cn": "...", "description": "...", "prsJsonConfigString": {"value": 10, "high": true, "autoAck": true}}}

    Wraps `POST /v1/alerts/`.

    - `parent_id`: tag UUID.
    - `value`: threshold stored in `prsJsonConfigString.value`.
    - `high=true`: fire when tag value >= `value`; otherwise when tag value < `value`.
    - `auto_ack`: auto-acknowledge when the condition clears.
    """
    return await _request(
        "POST",
        "/v1/alerts/",
        json_body=alert_create_payload(
            parent_id=parent_id,
            cn=cn,
            description=description,
            value=value,
            high=high,
            auto_ack=auto_ack,
            attrs=attrs,
        ),
    )


@mcp.tool
async def peresvet_alarms_get(
    *,
    parent_id: str | list[str] | None = None,
    get_children: bool = False,
    format_ts: bool = False,
    fired: bool = True,
    alert_id: str | None = None,
    start: str | int | None = None,
    finish: str | int | None = None,
    count: int | None = None,
) -> dict[str, Any]:
    """Read alarms.

    Запрос: GET /v1/alarms/?parentId=<uuid>&alertId=<uuid>&getChildren=false&fired=true&start=<мкс|ISO>&finish=<мкс|ISO>&count=<n>&format=false
    Тела нет. parentId — объект, тег, тревога или их список.

    Wraps `GET /v1/alarms/`. `parent_id` is an object, a tag, an alert,
    or a list of those. `alert_id` is the same as one alert `parent_id`.
    Omit both to read top-level objects and the Tags folder.
    `get_children=true` includes child objects; without `parent_id` it
    reads the whole object tree.

    - `fired=true` (default): the episode active at `finish` (default: now).
      `count` is ignored.
    - `fired=false` without `start` and `count`: state of every alarm at
      `finish`, including inactive ones.
    - `fired=false` with `start` or `count`: stored episodes per alarm.
      `count` is how many of the latest episodes to return (max 500).
    - `format_ts=true`: `fired`, `finish` and `acked` are local ISO 8601
      strings; otherwise they are integer microseconds.

    Each item has `id`, `cn`, `description`, `tagId`, `fired`, `finish`,
    `acked`.
    """
    parents: list[str] = []
    if parent_id is not None:
        parents.extend([parent_id] if isinstance(parent_id, str) else list(parent_id))
    if alert_id:
        parents.append(alert_id)
    query: dict[str, Any] = {
        "getChildren": get_children,
        "format": format_ts,
        "fired": fired,
    }
    if parents:
        query["parentId"] = parents
    if start is not None:
        query["start"] = start
    if finish is not None:
        query["finish"] = finish
    if count is not None and not fired:
        query["count"] = count
    return await _request("GET", "/v1/alarms/", params=alarms_query_to_params(query))


@mcp.tool
async def peresvet_alarm_ack(*, alarm_id: str, x: int | str | None = None) -> dict[str, Any]:
    """Acknowledge an alarm.

    Тело: PUT /v1/alarms/ {"id": "<uuid эпизода>", "x": "<микросекунды или ISO8601, нет — сейчас>"}

    Wraps `PUT /v1/alarms/`. `x` is the ack timestamp (ISO8601 or microseconds);
    omit it to use the platform current time.
    """
    payload: dict[str, Any] = {"id": alarm_id}
    if x is not None:
        payload["x"] = x
    return await _request("PUT", "/v1/alarms/", json_body=payload)


@mcp.tool
async def peresvet_connector_create(
    *,
    cn: str | None = None,
    parent_id: str | None = None,
    description: str | None = None,
    config: dict[str, Any] | None = None,
    linked_tags: list[dict[str, Any]] | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a connector, optionally with tag links.

    Тело: POST /v1/connectors/ {"parentId": "<uuid|нет>", "attributes": {"cn": "...", "description": "...", "prsJsonConfigString": {}}, "linkedTags": [{"tagId": "<uuid>", "attributes": {"prsJsonConfigString": {"source": {}, "maxDev": 0, "JSONata": "", "frequency": 0}}}]}

    Wraps `POST /v1/connectors/`.

    - `config` is stored as `prsJsonConfigString` (MQTT/broker settings depend on connector type).
    - `linked_tags[]` items need `tagId` and either `attributes` or compact
      `source` / `config` / `maxDev` / `JSONata` / `frequency`.
    """
    return await _request(
        "POST",
        "/v1/connectors/",
        json_body=connector_create_payload(
            cn=cn,
            parent_id=parent_id,
            description=description,
            config=config,
            linked_tags=linked_tags,
            attrs=attrs,
        ),
    )


@mcp.tool
async def peresvet_connector_update(
    *,
    connector_id: str,
    cn: str | None = None,
    description: str | None = None,
    config: dict[str, Any] | None = None,
    linked_tags: list[dict[str, Any]] | None = None,
    unlink_tags: list[str] | None = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Update a connector and its tag links.

    Тело: PUT /v1/connectors/ {"id": "<uuid>", "attributes": {"cn": "...", "prsJsonConfigString": {}}, "linkedTags": [{"tagId": "<uuid>", "attributes": {"prsJsonConfigString": {}}}], "unlinkTags": ["<uuid>"]}

    Wraps `PUT /v1/connectors/`. Use `unlink_tags` to detach tags.
    """
    return await _request(
        "PUT",
        "/v1/connectors/",
        json_body=connector_update_payload(
            connector_id=connector_id,
            cn=cn,
            description=description,
            config=config,
            linked_tags=linked_tags,
            unlink_tags=unlink_tags,
            attrs=attrs,
        ),
    )


@mcp.tool
async def peresvet_connector_copy(
    *,
    source_id: str,
    cn: str | None = None,
    copy_linked_tags: bool = False,
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Скопировать коннектор. POST /v1/connectors/ с sourceId.

    Тело: {"sourceId": "<uuid>", "copyLinkedTags": false, "attributes": {"cn": "имя копии"}}

    Общая команда — peresvet_node_copy. Отдельного адреса /copy у коннектора нет.
    copy_linked_tags=true копирует привязки тегов.
    """
    return await _request(
        "POST",
        "/v1/connectors/",
        json_body=copy_payload(
            source_id=source_id,
            cn=cn,
            attributes=attributes,
            extra={"copyLinkedTags": copy_linked_tags},
        ),
    )


@mcp.tool
async def peresvet_connector_command(*, connector_id: str, command: dict[str, Any]) -> dict[str, Any]:
    """Send a remote command to a connector over MQTT.

    Тело: POST /v1/connectors_app/ {"id": "<uuid коннектора>", "command": {"lines": ["команда"], "timeoutSec": 30, "maxOutputBytes": 100000, "logToPlatform": false}}

    Wraps `POST /v1/connectors_app/`.

    Typical `command` keys:
    - `lines`: shell lines executed on the connector host;
    - `timeoutSec`, `maxOutputBytes`, `logToPlatform`.
    Results appear in `peresvet_connector_command_output_tail`.
    """
    return await _request(
        "POST",
        "/v1/connectors_app/",
        json_body={"id": connector_id, "command": command},
    )


@mcp.tool
async def peresvet_connector_link_status(*, connector_id: str) -> dict[str, Any]:
    """MQTT link status of a connector (`mqttConnected`).

    Запрос: GET /v1/connectors_app/link_status?id=<uuid>

    Wraps `GET /v1/connectors_app/link_status`.
    """
    return await _request(
        "GET",
        "/v1/connectors_app/link_status",
        params=[("id", connector_id)],
    )


@mcp.tool
async def peresvet_connector_log_tail(*, connector_id: str) -> dict[str, Any]:
    """Recent connector log lines received over MQTT.

    Запрос: GET /v1/connectors_app/log_tail?id=<uuid>

    Wraps `GET /v1/connectors_app/log_tail`.
    """
    return await _request(
        "GET",
        "/v1/connectors_app/log_tail",
        params=[("id", connector_id)],
    )


@mcp.tool
async def peresvet_connector_command_output_tail(*, connector_id: str) -> dict[str, Any]:
    """Recent remote command output (`prsConnector.command_output`).

    Запрос: GET /v1/connectors_app/command_output_tail?id=<uuid>

    Wraps `GET /v1/connectors_app/command_output_tail`.
    """
    return await _request(
        "GET",
        "/v1/connectors_app/command_output_tail",
        params=[("id", connector_id)],
    )


@mcp.tool
async def peresvet_connector_services() -> dict[str, Any]:
    """List platform services registered in RabbitMQ as consume queues.

    Запрос: GET /v1/connectors_app/services без параметров и без тела.

    Wraps `GET /v1/connectors_app/services`.
    Use the returned names with `peresvet_connector_service_log_tail`.
    """
    return await _request("GET", "/v1/connectors_app/services")


@mcp.tool
async def peresvet_connector_service_log_tail(
    *,
    services: list[str] | None = None,
    limit: int = 400,
    clear: bool = False,
) -> dict[str, Any]:
    """Read the in-memory platform log filtered by service name.

    Запрос: GET /v1/connectors_app/service_log_tail?service=<имя>&service=<имя>&limit=400&clear=false

    Wraps `GET /v1/connectors_app/service_log_tail`.

    - `services`: queue names from `peresvet_connector_services`. Empty means no service filter.
    - `limit`: last lines per service, 1–2000.
    - `clear=true`: drop the buffer and return an empty result.
    """
    return await _request(
        "GET",
        "/v1/connectors_app/service_log_tail",
        params=service_log_params(services, limit=limit, clear=clear),
    )


@mcp.tool
async def peresvet_connector_service_log_clear(*, services: list[str] | None = None) -> dict[str, Any]:
    """Clear the in-memory platform log buffer for the given services.

    Запрос: DELETE /v1/connectors_app/service_log_tail?service=<имя> без тела.

    Wraps `DELETE /v1/connectors_app/service_log_tail`.
    """
    return await _request(
        "DELETE",
        "/v1/connectors_app/service_log_tail",
        params=service_log_params(services),
    )


@mcp.tool
async def peresvet_schedule_create(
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
    """Create a schedule.

    Тело: POST /v1/schedules/ {"parentId": "<uuid|нет>", "attributes": {"cn": "...", "description": "...", "prsJsonConfigString": {"interval_type": "hours", "interval_value": 1, "start": "<ISO8601>", "end": "<ISO8601>"}}}
    interval_type: seconds, minutes, hours, days.

    Wraps `POST /v1/schedules/`.

    - `interval_type`: `seconds` | `minutes` | `hours` | `days`.
    - `start` / `end`: ISO8601 timestamps.
    """
    return await _request(
        "POST",
        "/v1/schedules/",
        json_body=schedule_create_payload(
            cn=cn,
            parent_id=parent_id,
            description=description,
            start=start,
            interval_type=interval_type,
            interval_value=interval_value,
            end=end,
            attrs=attrs,
        ),
    )


@mcp.tool
async def peresvet_data_get(query: dict[str, Any] | None = None) -> dict[str, Any]:
    """Read tag data via GET `/v1/data/` using normal query params.

    Запрос: GET /v1/data/?tagId=<uuid>&start=<мкс|ISO>&finish=<мкс|ISO>&count=<n>&maxCount=<n>&timeStep=<мкс>&format=false&actual=false&value=<фильтр>&operation=<cn>&params=<json>
    Ответ — точки [x, y, q]: x время в микросекундах, y значение, q качество (0 — хорошее). Тела у GET нет.

    If `query` is omitted, an empty filter `{}` is used.

    Data points are returned as arrays in the order: `[x, y, q]`
    where `x` is timestamp (microseconds), `y` is value, `q` is quality.

    The backend can return data from historian, an integrational dataStorage,
    or a read method (`prsEntityTypeCode=1`) attached to the tag. An
    action-on-read method (`prsEntityTypeCode=3`) runs on the same read and
    publishes no reply. Storage together with a read method is a reply race:
    the platform keeps the first answer.

    Virtual method options:
    - arbitrary top-level query keys are forwarded to `/v1/data/` and become
      part of the virtual method `clientRequest` for `clientJsonata` parameters.
      Example: `{"tagId": "...", "calendarTagId": "...", "finish": "..."}`.

    A video-stream tag (`prsValueTypeCode=6`) does not return `[x, y, q]`.
    The same URL streams MJPEG, a JPEG snapshot, or an MP4 fragment.
    This JSON tool is for historian, virtual and integrational values.
    Camera motion uses `peresvet_ptz`.

    Advanced options for integrational tabular tags:
    - `query.operation` (str): operation `cn`. Optional. One GET operation is
      used as-is; several GET operations require `prsDefault=true` on one of them.
    - `query.params` (dict): optional values forwarded to `/v1/data`.
      Example: `{"allRecordsAsValue": false}`.
    - convenience key `query.allRecordsAsValue` is auto-mapped to
      `query.params.allRecordsAsValue`.
    """
    return await _request("GET", "/v1/data/", params=prepare_data_query(query))


@mcp.tool
async def peresvet_ptz(
    *,
    tag_id: str,
    action: str = "status",
    pan: float | None = None,
    tilt: float | None = None,
    zoom: float | None = None,
    token: str | None = None,
    image: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Control the camera bound to a video-stream tag.

    Запрос status: GET /v1/ptz/?tagId=<uuid>&action=status
    Тело остальных действий: POST /v1/ptz/ {"tagId": "<uuid>", "action": "move|step|pulse|stop|home|preset|image|image_set", "pan": 0, "tilt": 0, "zoom": 0, "token": "<preset>", "brightness": 0}
    Поля image при image_set пишутся в корень тела, не в объект image.

    `tag_id` is the tag with `prsValueTypeCode=6`.
    `action=status` uses `GET /v1/ptz/`. Every other action uses `POST /v1/ptz/`.

    Actions:
    - `status`: profile, pan, tilt, zoom and presets.
    - `move`: continuous pan/tilt/zoom in [-1, 1] until `stop` or an 8 second timeout.
    - `step`: one relative shift with the same three fields.
    - `pulse`: one zoom step; the sign of `zoom` picks the direction.
    - `stop`: stop pan and tilt.
    - `home`: undo moves made since the capture service started, then go home.
    - `preset`: go to `token`.
    - `image`: current image settings and allowed values.
    - `image_set`: write fields from `image` (`brightness`, `contrast`, `saturation`,
      `sharpness`, `backlight`, `wideDynamicRange`, `irCut`, `whiteBalance`).

    Errors use `error.code` and `error.message`: 422 unknown tag, 409 disabled tag,
    424 tag without a camera, 502 camera rejected the command.
    """
    if action == "status":
        return await _request("GET", "/v1/ptz/", params=[("tagId", tag_id), ("action", "status")])
    return await _request(
        "POST",
        "/v1/ptz/",
        json_body=ptz_command_payload(
            tag_id=tag_id,
            action=action,
            pan=pan,
            tilt=tilt,
            zoom=zoom,
            token=token,
            image=image,
        ),
    )


if ENABLE_V2:
    @mcp.tool
    async def peresvet_datastorages_v2_read(query: dict[str, Any] | None = None) -> dict[str, Any]:
        """Read dataStorages via `/v2/dataStorages/` (operations support).

        Запрос: GET /v2/dataStorages/?id=<uuid>&base=<uuid>&scope=0|1|2&getLinkedTags=true&getLinkedAlerts=true&attributes=cn

        Use `getLinkedTags=true` to include tag links (with child `operations`
        for integrational links). Use `getLinkedAlerts=true` to include linked alerts.
        """
        q = query or {}
        params = crud_query_to_params(q)
        return await _request("GET", "/v2/dataStorages/", params=params)

    @mcp.tool
    async def peresvet_datastorages_v2_create(payload: dict[str, Any]) -> dict[str, Any]:
        """Create dataStorage via POST `/v2/dataStorages/`.

        Тело: {"parentId": "<uuid|нет>", "attributes": {"cn": "...", "prsEntityTypeCode": 2, "prsJsonConfigString": {"dsn": "postgresql://..."}}, "linkedTags": [{"tagId": "<uuid>", "attributes": {}, "operations": [{"attributes": {"cn": "select", "prsEntityTypeCode": 0, "prsJsonConfigString": {"query": "select 1"}}, "parameters": [{"attributes": {"cn": "start", "prsJsonConfigString": {"JSONata": "$.start"}}}]}]}]}

        Notes for integrational relational storage (`prsEntityTypeCode=2`):
        - Operations are passed as child nodes of tag link:
          `linkedTags[].operations[]`.
        - Operation attributes live in `linkedTags[].operations[].attributes`
          (including `cn`, `prsEntityTypeCode`, `prsJsonConfigString`).
        - SQL params mapping is defined in operation parameters as
          `linkedTags[].operations[].parameters[].attributes.prsJsonConfigString.JSONata`.
        """
        return await _request("POST", "/v2/dataStorages/", json_body=payload)

    @mcp.tool
    async def peresvet_integrational_datastorage_create(
        *,
        cn: str,
        dsn: str,
        description: str | None = None,
        parent_id: str | None = None,
        linked_tags: list[dict[str, Any]] | None = None,
        attrs: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create an integrational relational dataStorage (`prsEntityTypeCode=2`).

        Тело: POST /v2/dataStorages/ как у peresvet_datastorages_v2_create. prsEntityTypeCode всегда 2, dsn лежит в prsJsonConfigString.dsn.

        Wraps `POST /v2/dataStorages/`.

        - `dsn`: asyncpg/PostgreSQL DSN stored in `prsJsonConfigString.dsn`.
        - `linked_tags[]`: items with `tagId`, optional `attributes`, and
          `operations[]`.
        - `operations[].prsEntityTypeCode`: 0 GET, 1 SET.
        - `operations[].query`: SQL with named params like `:start`.
        - `operations[].parameters[]`: items with `cn` and `config.JSONata`.
        """
        attributes: dict[str, Any] = {
            "cn": cn,
            "prsEntityTypeCode": 2,
            "prsJsonConfigString": {"dsn": dsn},
        }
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
            "linkedTags": [linked_tag_payload(link) for link in linked_tags or []],
        }
        if parent_id is not None:
            payload["parentId"] = parent_id
        return await _request("POST", "/v2/dataStorages/", json_body=payload)

    @mcp.tool
    async def peresvet_datastorages_v2_update(payload: dict[str, Any]) -> dict[str, Any]:
        """Update dataStorage via PUT `/v2/dataStorages/`.

        Тело: {"id": "<uuid>", "attributes": {"cn": "...", "prsJsonConfigString": {"dsn": "..."}}, "linkedTags": [{"tagId": "<uuid>", "operations": [...]}], "unlinkTags": ["<uuid>"]}

        For integrational relational setup use:
        - `linkedTags` to attach/update tag link configuration and child `operations`;
        - `unlinkTags` to detach tags.
        """
        return await _request("PUT", "/v2/dataStorages/", json_body=payload)

    @mcp.tool
    async def peresvet_integrational_datastorage_update(
        *,
        datastorage_id: str,
        cn: str | None = None,
        dsn: str | None = None,
        description: str | None = None,
        linked_tags: list[dict[str, Any]] | None = None,
        unlink_tags: list[str] | None = None,
        attrs: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update an integrational relational dataStorage and its tag operations.

        Тело: PUT /v2/dataStorages/ {"id": "<uuid>", "attributes": {"cn": "...", "prsJsonConfigString": {"dsn": "..."}}, "linkedTags": [...], "unlinkTags": ["<uuid>"]}

        Wraps `PUT /v2/dataStorages/`. Passing `linked_tags` replaces operations
        for the specified tag links according to the v2 backend contract.
        """
        attributes: dict[str, Any] = {}
        if cn is not None:
            attributes["cn"] = cn
        if description is not None:
            attributes["description"] = description
        if dsn is not None:
            attributes["prsJsonConfigString"] = {"dsn": dsn}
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

        payload: dict[str, Any] = {
            "id": datastorage_id,
            "linkedTags": [linked_tag_payload(link) for link in linked_tags or []],
        }
        if attributes:
            payload["attributes"] = attributes
        if unlink_tags is not None:
            payload["unlinkTags"] = unlink_tags
        return await _request("PUT", "/v2/dataStorages/", json_body=payload)

    @mcp.tool
    async def peresvet_integrational_tag_operations_update(
        *,
        datastorage_id: str,
        tag_id: str,
        operations: list[dict[str, Any]],
        link_attributes: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Replace GET/SET operations for one integrational tag link.

        Тело: PUT /v2/dataStorages/ {"id": "<uuid хранилища>", "linkedTags": [{"tagId": "<uuid>", "attributes": {}, "operations": [{"attributes": {"cn": "select", "prsEntityTypeCode": 0, "prsJsonConfigString": {"query": "select 1"}}, "parameters": [{"attributes": {"cn": "start", "prsJsonConfigString": {"JSONata": "$.start"}}}]}]}]}

        `operations` accepts compact operation objects:
        `{"cn": "select", "prsEntityTypeCode": 0, "query": "...", "parameters": [{"cn": "start", "config": {"JSONata": "$.start"}}]}`.
        """
        link: dict[str, Any] = {
            "tagId": tag_id,
            "attributes": link_attributes or {},
            "operations": operations,
        }
        payload = {
            "id": datastorage_id,
            "linkedTags": [linked_tag_payload(link)],
        }
        return await _request("PUT", "/v2/dataStorages/", json_body=payload)

    @mcp.tool
    async def peresvet_datastorages_v2_delete(*, datastorage_id: str | list[str]) -> dict[str, Any]:
        """Delete one or more dataStorages via DELETE `/v2/dataStorages/`.

        Тело: {"id": "<uuid>"} или {"id": ["<uuid>"]}
        """
        return await _request(
            "DELETE",
            "/v2/dataStorages/",
            json_body={"id": datastorage_id},
        )


@mcp.tool
async def peresvet_data_set(
    data: Annotated[
        list[TagDataWrite],
        Field(
            description=(
                "Записи тегов. Тело POST /v1/data/ — {\"data\": [{\"tagId\", \"data\"}]}, "
                "не {\"tags\": ...}. Точка — [x, y, q]: x время в микросекундах, y значение, "
                "q качество (0 — хорошее)."
            ),
        ),
    ],
) -> dict[str, Any]:
    """Записать значения тегов. POST /v1/data/.

    Тело запроса только такое:

    {"data": [{"tagId": "<uuid>", "data": [[1733570000000000, 123.0, 0]]}]}

    Ключ верхнего уровня — data. Ключа tags нет: с ним платформа отвечает 422.
    Точка — [x, y, q]: x время (микросекунды Unix или ISO8601), y значение,
    q код качества. q=0 или точка [x, y] — хорошее значение. Число 1 хорошим
    качеством не является. Короткая точка [y] пишет значение на текущий момент.
    Первый элемент — время, не значение.

    Платформа публикует prsTag.app.data_set.<tag> и ждёт один ответ.
    Метод записи (тип 2) и привязка к хранилищу отвечают на одно сообщение,
    сохраняется первый ответ. Действие при записи (тип 4) выполняется и не отвечает.
    operation и params нужны только интеграционному тегу.
    """
    try:
        body = data_set_body(data)
    except ValidationError as ex:
        return {"ok": False, "status": 422, "url": "", "data": {"error": str(ex)}}
    return await _request("POST", "/v1/data/", json_body=body)


@mcp.tool
async def peresvet_datafunc_get(query: dict[str, Any] | None = None) -> dict[str, Any]:
    """Aggregated tag data via GET `/v1/datafunc/`.

    Запрос: GET /v1/datafunc/?tagId=<uuid>&start=<мкс|ISO>&finish=<мкс|ISO>&timeStep=<мкс>&format=false
    Те же ключи, что у peresvet_data_get. Тела нет.

    Query keys match `peresvet_data_get` (`tagId`, `start`, `finish`, `timeStep`,
    `format`, extra client keys for virtual methods). Use this instead of
    `/v1/data/` when the client needs duration/code aggregations.
    """
    return await _request("GET", "/v1/datafunc/", params=prepare_data_query(query))


def main() -> None:
    # Note: FastMCP HTTP transport serves MCP endpoint at `/mcp`.
    # SSE is legacy but kept for compatibility with existing setup.
    if MCP_TRANSPORT == "stdio":
        mcp.run()
    else:
        mcp.run(transport=MCP_TRANSPORT, host=MCP_HOST, port=MCP_PORT)


if __name__ == "__main__":
    main()

