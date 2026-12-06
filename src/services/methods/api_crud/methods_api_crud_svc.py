"""
Модуль содержит примеры запросов и ответов на них, параметров которые могут входить в
запрос, в сервисе methods.
"""
import sys
from typing import List, Optional
import json
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from fastapi import APIRouter, Depends, Query

sys.path.append(".")

from src.common import api_crud_svc as svc
from src.common.authorization import authorize_action
from src.services.methods.api_crud.methods_api_crud_settings import MethodsAPICRUDSettings

class MethodCreateAttributes(svc.NodeAttributes):
    prsMethodAddress: str = Field(" ", title="Адрес метода")
    prsEntityTypeCode: int = Field(
        0,
        title="Тип метода",
        description=(
            "0 — вычислительный (инициаторы, запись результата в БД); "
            "1 — чтение: значение GET /v1/data берётся из метода; "
            "2 — запись: метод принимает данные SET /v1/data; "
            "3 — действие при чтении: метод получает data_get и ответ не отправляет; "
            "4 — действие при записи: метод получает data_set и ответ не отправляет."
        ),
    )  # type: ignore
    prsCatalogMethodId: Optional[str] = Field(
        None,
        title="Метод каталога",
        description="entryUUID метода из cn=methods. Для локального метода не задаётся.",
    )
    prsVariadic: Optional[bool] = Field(
        None,
        title="Произвольное число параметров",
        description=(
            "Факультативный атрибут метода каталога. Если true, ни число параметров "
            "экземпляра, ни их типы не сверяются со слотами каталога. "
            "Если атрибут не задан, арность и типы фиксированы."
        ),
    )

class MethodUpdateAttributes(svc.NodeAttributes):
    prsMethodAddress: Optional[str] = None
    prsEntityTypeCode: Optional[int] = None
    prsCatalogMethodId: Optional[str] = None
    prsVariadic: Optional[bool] = None

class MethodParameterAttributes(svc.NodeAttributes):
    prsValueTypeCode: Optional[int] = Field(
        None,
        title="Тип параметра",
        description="1 — целый, 2 — вещественный, 3 — строка, 4 — json.",
    )

class MethodParameter(svc.NodeCreate):
    attributes: MethodParameterAttributes = Field(default_factory=MethodParameterAttributes)  # type: ignore[assignment]

class MethodCreate(svc.NodeCreate):
    attributes: MethodCreateAttributes = Field(title="Атрибуты метода", required=True)  # type: ignore[assignment]
    catalogMethodId: Optional[str] = Field(
        None,
        title="Метод каталога",
        description="То же, что attributes.prsCatalogMethodId.",
    )
    initiatedBy: str | list[str] | None = Field(
        None,
        title="Список id тегов, расписаний и тревог, инициирующих вычисление.",
        description="У тревоги выбираются события: срабатывание, пропадание и квитирование.",
    )
    alertEvents: dict[str, list[str]] | None = Field(
        None,
        title="События тревог-инициаторов.",
        description=(
            "Ключ — id тревоги из initiatedBy. Значение — непустой набор из "
            "alarm_on (срабатывание), alarm_off (пропадание) и alarm_acked (квитирование). "
            "Нет поля — только срабатывание. Пустой набор нельзя. "
            "Теги и расписания событий не выбирают."
        ),
    )
    parameters: List[MethodParameter] | None = Field(
        None,
        title="Параметры метода.",
        description=(
            "При создании параметров метода они должны быть пронумерованы ",
            "с помощью атрибута prsIndex. В противном случае параметры ",
            "будут переданы в вычислительный метод в случайном порядке."
        )
    )

    @field_validator("initiatedBy")
    @classmethod
    def make_initiatedBy_as_array(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [v]
        return v

    @model_validator(mode="after")
    def alert_events_belong_to_initiators(self):
        events = self.alertEvents
        if not events:
            return self
        raw_initiators = self.initiatedBy or []
        if isinstance(raw_initiators, str):
            raw_initiators = [raw_initiators]
        known = {str(item) for item in raw_initiators}
        allowed = {"alarm_on", "alarm_off", "alarm_acked"}
        for key, names in events.items():
            if str(key) not in known:
                raise ValueError(f"alertEvents: '{key}' нет в initiatedBy.")
            if not isinstance(names, list) or not names:
                raise ValueError("Пустой набор событий тревоги нельзя.")
            for name in names:
                if name not in allowed:
                    raise ValueError(f"Неизвестное событие тревоги '{name}'.")
        return self

class MethodRead(svc.NodeRead):
    pass

class OneMethodInReadResult(svc.OneNodeInReadResult):
    attributes: dict = Field(title="Атрибуты метода", required=True)
    parameterCount: int | None = Field(
        None,
        title="Число параметров метода каталога",
        description="Только для чтения. Считается по дочерним prsMethodParameter.",
    )
    initiatedBy: str | list[str] = Field(
        [],
        title="Список id тегов, расписаний и тревог, инициирующих вычисление.",
        description="У тревоги выбираются события: срабатывание, пропадание и квитирование.",
    )
    alertEvents: dict[str, list[str]] | None = Field(
        None,
        title="События тревог-инициаторов.",
        description=(
            "Только явно сохранённый набор. Нет поля — у тревоги только срабатывание. "
            "Теги и расписания сюда не входят."
        ),
    )
    parameters: List[dict] = Field(
        [],
        title="Параметры метода.",
        description=(
            "При создании параметров метода они должны быть пронумерованы ",
            "с помощью атрибута prsIndex. В противном случае параметры ",
            "будут переданы в вычислительный метод в случайном порядке."
        )
    )

class MethodReadResult(svc.NodeReadResult):
    data: list[OneMethodInReadResult] = Field(title="Список узлов") # type: ignore


class MethodUpdate(MethodCreate):
    # не было поля для id, для обновляемого метода
    id: str = Field(title="id обновляемого метода")
    attributes: MethodUpdateAttributes | None = None # type: ignore

class MethodDescriptionImport(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    yaml: str = Field(title="Текст описания методов в YAML")
    parentId: str | None = Field(None, title="Папка каталога или пусто для корня «Методы»")
    probe: bool = Field(False, title="После создания выполнить пробный вызов каждого метода")

    @field_validator("parentId")
    @classmethod
    def validate_description_parent(cls, v: str | None) -> str | None:
        if v in (None, "", "methods"):
            return None
        return svc.valid_uuid(v)


class MethodCopy(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    sourceId: str = Field(title="Id копируемого метода")
    parentId: str = Field(title="Id тега или тревоги-родителя для новой копии")

    @field_validator("sourceId")
    @classmethod
    def validate_copy_source(cls, v: str) -> str:
        return svc.valid_uuid(v)

    @field_validator("parentId")
    @classmethod
    def validate_copy_parent(cls, v: str) -> str:
        return svc.valid_parent_ref(v)

class MethodsAPICRUD(svc.APICRUDSvc):
    """Сервис работы с методами в иерархии.

    Формат ожидаемых сообщений

    """

    def __init__(self, settings: MethodsAPICRUDSettings, *args, **kwargs):
        super().__init__(settings, *args, **kwargs)

    async def _create(self, payload: MethodCreate) -> dict:
        return await super()._create(payload=payload)

    async def _read(self, payload: MethodRead) -> dict:
        return await super()._read(payload=payload)

    async def _update(self, payload: dict) -> dict:
        return await super()._update(payload=payload)

settings = MethodsAPICRUDSettings()

app = MethodsAPICRUD(settings=settings, title="`MethodsAPICRUD` service")

router = APIRouter(prefix=f"{settings.api_version}/methods")

error_handler = svc.ErrorHandler()

@router.post("/", response_model=svc.NodeCreateResult, status_code=201)
async def create(payload: dict, error_handler: svc.ErrorHandler = Depends()):
    """
    Метод добавляет метод в иерархию.

    **Запрос:**

        .. http:example::
            :request: ../../../../docs/source/samples/methods/addMethodIn.txt
            :response: ../../../../docs/source/samples/methods/addMethodOut.txt

        * **folder** (bool) - поле базового POST. Если ``true``, создаётся
          папка ``prsFolder``, а не метод. По умолчанию ``false``.
        * **parentId** (str) - Id родительского узла. Обязательное поле.
        * **initiatedBy** (str | list[str]) - Список id тегов, расписаний и тревог,
          инициирующих вычисление. У тревоги выбираются события. Необязательный атрибут.
        * **alertEvents** (dict) - События тревог из ``initiatedBy``:
          ``alarm_on`` (срабатывание), ``alarm_off`` (пропадание),
          ``alarm_acked`` (квитирование). Нет поля — только срабатывание.
          Пустой набор нельзя. Необязательный атрибут.
        * **attributes** (dict) - Атрибуты метода. Обязательное поле. Включает в себя:

          * **prsMethodAddress** (str) - Адрес метода. Обязательное поле.
          * **prsEntityTypeCode** (int) - Тип метода: ``0`` — вычислительный (инициаторы,
            запись результата в БД); ``1`` — чтение (значение для GET ``/v1/data/``
            берётся из метода); ``2`` — запись (метод принимает данные SET ``/v1/data/``);
            ``3`` — действие при чтении (сообщение ``data_get`` обрабатывается, ответ не отправляется);
            ``4`` — действие при записи (сообщение ``data_set`` обрабатывается, ответ не отправляется).
            Необязательное поле.
          * **prsVariadic** (bool) - Факультативный атрибут. Если ``true``, метод каталога
            принимает произвольное число параметров любых типов. Если атрибут не задан,
            число и типы параметров экземпляра должны совпадать со списком каталога.

        * **parameters** (List[MethodParameter]) - Параметры метода. Необязательное поле.

          * **MethodParameter** - Включает в себя:

            * **attributes** (dict) - Атрибуты узла. Необязательное поле.

                * **cn** (str) - имя тега. Необязательный атрибут.
                * **description** (str) - описание экземпляра. Необязательный атрибут.
                * **prsJsonConfigString** (str) - Строка содержит, в случае необходимости,
                    конфигурацию узла. Интерпретируется сервисом, управляющим сущностью,
                    которой принадлежит экземпляр. Необязательный аттрибут
                * **prsActive** (bool) - Определяет, активен ли экземпляр. Необязательный атрибут.
                * **prsDefault** (bool) - Если = ``True``, то данный экземпляр. Необязательный атрибут.
                    считаеться узлом по умолчанию в списке равноправных узлов данного уровня иерархии.
                    Необязательный атрибут.
                * **prsIndex** (int) - Если у узлов одного уровня иерархии проставлены индексы, то
                    перед отдачей клиенту списка экземпляров они сортируются соответственно  их индексам. Необязательный атрибут.


    **Ответ:**

        * **id** (uuid) - id созданного тега
        * **detail** (str) - пояснения к ошибке

    """
    if payload.get("sourceId"):
        try:
            p_copy = MethodCopy.model_validate(payload)
        except Exception as ex:
            res = {"error": {"code": 422, "message": f"Несоответствие входных данных: {ex}"}}
            app._logger.exception(res)
            await error_handler.handle_error(res)
        body = p_copy.model_dump(exclude_none=True)
        await authorize_action(
            "prsMethod.copy",
            resource={"sourceId": body["sourceId"], "parentId": body["parentId"]},
            payload=body,
        )
        res = await app._post_message(
            mes=body,
            reply=True,
            routing_key="prsMethod.api_crud.copy",
        )
        await error_handler.handle_error(res)
        return res
    try:
        p = MethodCreate.model_validate(payload)
    except Exception as ex:
        res = {"error": {"code": 422, "message": f"Несоответствие входных данных: {ex}"}}
        app._logger.exception(res)
        await error_handler.handle_error(res)
    res = await app._create(p)
    await error_handler.handle_error(res)
    return res

@router.post("/copy", response_model=svc.NodeCreateResult, status_code=201)
async def copy_method(payload: MethodCopy, error_handler: svc.ErrorHandler = Depends()):
    body = payload.model_dump(exclude_none=True)
    await authorize_action(
        "prsMethod.copy",
        resource={"sourceId": body["sourceId"], "parentId": body["parentId"]},
        payload=body,
    )
    res = await app._post_message(
        mes=body,
        reply=True,
        routing_key="prsMethod.api_crud.copy",
    )
    await error_handler.handle_error(res)
    return res

@router.get("/", response_model=MethodReadResult | None, status_code=200, response_model_exclude_none=True)
async def read(
    id: list[str] | None = Query(None),
    base: str | None = None,
    deref: bool = True,
    scope: int = 1,
    hierarchy: bool = False,
    getParent: bool = False,
    attributes: list[str] | None = Query(None),
    filter: str | None = None,
    q: str | None = None,
    payload: MethodRead | None = None,
    error_handler: svc.ErrorHandler = Depends(),
):
    if q is not None or payload is not None:
        res = await app.api_get_read(MethodRead, q, payload)
    else:
        body: dict = {
            "deref": deref,
            "scope": scope,
            "hierarchy": hierarchy,
            "getParent": getParent,
        }
        if id is not None:
            body["id"] = id
        if base is not None:
            body["base"] = base
        if attributes is not None:
            body["attributes"] = attributes
        if filter is not None:
            body["filter"] = json.loads(filter)
        p = MethodRead.model_validate(body)
        res = await app._read(p)
    await error_handler.handle_error(res)
    return res

@router.put("/", status_code=202)
async def update(payload: dict, error_handler: svc.ErrorHandler = Depends()):
    try:
        svc.coerce_prs_json_strings_in_mapping_tree(payload)
        MethodUpdate.model_validate(payload)
    except Exception as ex:
        res = {"error": {"code": 422, "message": f"Несоответствие входных данных: {ex}"}}
        app._logger.exception(res)
        await error_handler.handle_error(res)

    res = await app._update(payload=payload)
    await error_handler.handle_error(res)
    return res

@router.delete("/", status_code=202)
async def delete(payload: svc.NodeDelete, error_handler: svc.ErrorHandler = Depends()):
    res = await app._delete(payload)
    await error_handler.handle_error(res)
    return res

@router.post("/description", status_code=200)
async def import_description(payload: MethodDescriptionImport, error_handler: svc.ErrorHandler = Depends()):
    """Загружает YAML-описание папок и методов. При probe=true делает пробный вызов каждого метода."""
    body = payload.model_dump(exclude_none=True)
    await authorize_action(
        "prsMethod.create",
        resource={"parentId": body.get("parentId"), "kind": "description"},
        payload=body,
    )
    res = await app._post_message(
        mes=body,
        reply=True,
        routing_key="prsMethod.api_crud.description.import",
    )
    if isinstance(res, dict) and res.get("error"):
        await error_handler.handle_error(res)
        return res
    checks = []
    if payload.probe and isinstance(res, dict):
        for item in res.get("probes") or []:
            if not item.get("id"):
                checks.append(
                    {
                        "ok": False,
                        "cn": item.get("cn") or "",
                        "path": item.get("path") or "",
                        "address": item.get("address") or "",
                        "arguments": item.get("arguments") or [],
                        "error": "Метод не создан, пробный вызов не запускался.",
                    }
                )
                continue
            check = await app._post_message(
                mes=item,
                reply=True,
                routing_key="prsMethod.app.probe",
            )
            if not isinstance(check, dict):
                check = {"ok": False, "cn": item.get("cn") or "", "address": item.get("address") or "", "error": "Пустой ответ пробного вызова."}
            checks.append(check)
    if isinstance(res, dict):
        res = dict(res)
        res["checks"] = checks
    return res


app.include_router(router, tags=["methods"])
