"""
Модуль содержит классы, описывающие форматы входных данных для команд,
а также класс APICRUDSvc - базовый класс для всех сервисов
<сущность>_api_crud.
"""
import json
from typing import Any, Union
from uuid import UUID


def coerce_prs_json_config_string_value(v: Any) -> Any:
    """Нормализует prsJsonConfigString: JSON из textarea (str) -> dict; иначе без изменений.

    Пустая/пробельная строка -> ``None``. Не-объект JSON (массив, число) -> ValueError.
    """
    if v is None or isinstance(v, dict):
        return v
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        parsed = json.loads(s)
        if not isinstance(parsed, dict):
            raise ValueError("prsJsonConfigString должен быть JSON-объектом (словарём)")
        return parsed
    return v


def coerce_optional_directory_string(v: Any) -> Any:
    """Пустая DirectoryString -> ``None``.

    OpenLDAP отклоняет нулевую длину (``description: ""``) с Invalid syntax.
    Пробельный плейсхолдер ``" "`` не трогаем.
    """
    if isinstance(v, str) and not v:
        return None
    if isinstance(v, list) and all(
        item is None or (isinstance(item, str) and not item) for item in v
    ):
        return None
    return v


def coerce_prs_json_strings_in_mapping_tree(obj: Any) -> None:
    """Рекурсивно нормализует сырой PUT/POST dict (без model_dump).

    * ``prsJsonConfigString``-строка -> dict или ``None``;
    * пустая ``description`` -> ``None``.
    """
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if k == "prsJsonConfigString" and isinstance(v, str):
                obj[k] = coerce_prs_json_config_string_value(v)
            elif k == "description":
                obj[k] = coerce_optional_directory_string(v)
                if obj[k] is not None:
                    coerce_prs_json_strings_in_mapping_tree(obj[k])
            else:
                coerce_prs_json_strings_in_mapping_tree(v)
    elif isinstance(obj, list):
        for item in obj:
            coerce_prs_json_strings_in_mapping_tree(item)
from pydantic import BaseModel, Field, field_validator, ConfigDict
from fastapi import HTTPException
from src.common.base_svc import BaseSvc
from src.common.api_crud_settings import APICRUDSettings
from src.common.authorization import authorize_action

def valid_parent_ref(value: Any) -> Any:
    """Родитель узла: UUID или короткое имя корня ветки.

    Имя не сверяется со списком сервисов. Новый сервис добавляет свой
    корень под ``cn=prs``, и общий CRUD этот набор не знает.
    """
    if value is None:
        return value
    if not isinstance(value, str):
        return valid_uuid(value)
    text = value.strip()
    if not text:
        return None
    try:
        UUID(text)
        return text
    except ValueError:
        pass
    from src.common.hierarchy_folders import bare_root_name, node_ref_error

    if bare_root_name(text):
        return text
    raise ValueError(node_ref_error(text) or "Некорректный идентификатор узла.")


def valid_uuid(id: str | list[str]) -> str | list[str]:
    """Валидатор идентификаторов.
    Идентификатор должен быть в виде GUID.
    """
    if id is not None:
        try:
            if isinstance(id, str):
                UUID(id)
            else:
                for item in id:
                    UUID(item)
        except ValueError as ex:
            raise ValueError('id должен быть в виде GUID') from ex
    return id

def valid_uuid_for_read(id: str | list[str]) -> str | list[str]:
    """Валидатор идентификаторов.
    Идентификатор должен быть в виде GUID.
    """
    if id is not None:
        try:
            # специальный случай, будем отдавать пустой массив
            if isinstance(id, str):
                id_stripped = id.strip()
                if id_stripped == "":
                    return id_stripped
                UUID(id)
            else:
                for item in id:
                    UUID(item)
        except ValueError as ex:
            raise ValueError('id должен быть в виде GUID') from ex
    return id


# base может быть пустой строкой
def valid_base(base: str | None) -> str | list[str] | None:
    if base is None:
        return base
    if base.strip() == "":
        return None
    if base == "prs":
        return base
    return valid_uuid(base)

# класс с методами обработки ошибок в выводе для пользователя
class ErrorHandler:
    async def handle_error(self,res):
        if res is not None:
            if "error" in res:
                raise HTTPException(status_code=res["error"]["code"], detail=res["error"]["message"])

class NodeAttributes(BaseModel):
    """Атрибуты для создания базового узла.
    """
    # https://giters.com/pydantic/pydantic/issues/6322
    model_config = ConfigDict(protected_namespaces=())

    cn: str | None = Field(None, title="Имя узла")
    description: str | None = Field(None, title="Описание",
        description="Описание экземпляра.")
    prsJsonConfigString: dict | None = Field(None, title="Конфигурация экземпляра.",
        description=(
            "Строка содержит, в случае необходимости, конфигурацию узла. "
            "Интерпретируется сервисом, управляющим сущностью, которой "
            "принадлежит экземпляр."
        ))
    prsActive: bool = Field(True, title="Флаг активности.",
        description=(
            "Определяет, активен ли экземпляр. Применяется, к примеру, "
            "для временного 'выключения' экземпляра на время, пока он ещё "
            "недонастроен."
        )
    )

    prsDefault: bool | None = Field(None, title="Сущность по умолчанию.",
        description=(
            "Если = ``true``, то данный экземпляр считается узлом по умолчанию "
            "в списке равноправных узлов данного уровня иерархии."
        )
    )
    prsEntityTypeCode: int | None = Field(None, title="Тип узла.",
        description=(
            "Атрибут используется для определения типа. К примеру, "
            "хранилища данных могут быть разных типов."
        )
    )
    prsIndex: int | None = Field(None, title="Индекс узла.",
        description=(
            "Если у узлов одного уровня иерархии проставлены индексы, то "
            "перед отдачей клиенту списка экземпляров они сортируются "
            "в соответствии с их индексами."
        )
    )

    @field_validator("description", mode="before")
    @classmethod
    def coerce_description(cls, v: Any) -> Any:
        return coerce_optional_directory_string(v)

    @field_validator("prsJsonConfigString", mode="before")
    @classmethod
    def coerce_prs_json_config_string(cls, v: Any) -> Any:
        return coerce_prs_json_config_string_value(v)

class NodeCreate(BaseModel):
    """Базовый класс для команды создания экземпляра сущности.
    """
    # https://giters.com/pydantic/pydantic/issues/6322
    model_config = ConfigDict(protected_namespaces=())

    folder: bool = Field(
        False,
        title="Создать папку вместо экземпляра сущности",
        description=(
            "Если true, в той же ветке создаётся пользовательская папка "
            "``prsFolder``, а не экземпляр этой сущности. "
            "По умолчанию false: запрос создаёт обычный узел."
        ),
    )
    parentId: str | None = Field(None, title="Id родительского узла",
        description=(
            "Идентификатор родительского узла. "
            "Если используется в команде создания узла, то в случае "
            "отсутствия экзмепляр создаётся в базовом для данной "
            "сущности узле. "
            "При использовании в команде изменения узла трактуется как новый "
            "родительский узел."
        ))
    attributes: NodeAttributes = Field(
        NodeAttributes(
            cn=None,
            description=None,
            prsJsonConfigString=None,
            prsActive=True,
            prsDefault=None,
            prsEntityTypeCode=None,
            prsIndex=None
        ),
        title="Атрибуты узла"
    )

    @field_validator("parentId")
    @classmethod
    def validate_parent_id(cls, v: Any) -> Any:
        return valid_parent_ref(v)
class NodeDelete(BaseModel):
    """Базовый класс, описывающий параметры
    команды для удаления узла.
    """
    # https://giters.com/pydantic/pydantic/issues/6322
    model_config = ConfigDict(protected_namespaces=())

    id: str | list[str] = Field(title="Идентификатор(ы) узла.",
        description=(
            "Идентификатор(ы) удаляемого(изменяемого) узла "
            "должен быть в виде uuid."
        )
    )

    @field_validator("id")
    @classmethod
    def make_id_as_array(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [v]
        return v

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: Any) -> Any:
        return valid_uuid(v)
class NodeUpdate(NodeCreate):
    """Базовый класс для изменения узла
    """
    id: str = Field(title="Идентификатор изменяемого узла.",
                    description="Должен быть в формате GUID.")

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: Any) -> Any:
        return valid_uuid(v)

    @field_validator("parentId")
    @classmethod
    def validate_update_parent_id(cls, v: Any) -> Any:
        return valid_parent_ref(v)
class NodeRead(BaseModel):
    """Базовый класс, описывающий параметры для команды
    поиска/чтения узлов.
    """
    # https://giters.com/pydantic/pydantic/issues/6322
    model_config = ConfigDict(protected_namespaces=())

    id: str | list[str] | None = Field(
        None,
        title="Идентификатор(ы) узлов.",
        description=(
            "Если уазан(ы), то возвращаются данные по указанному(ым) "
            "узлам. В этом случае ключи `base`, `scope`, `filter` "
            "не принимаются во внимание."
        )
    )
    base: str | None = Field(
        None,
        title="Базовый узел для поиска.",
        description="Если не указан, то поиск ведётся от главного узла иерархии."
    )
    deref: bool = Field(
        True,
        title="Флаг разыменования ссылок.",
        description="По умолчанию = true."
    )
    scope: int = Field(
        1,
        title="Масштаб поиска.",
        description=(
            "0 - получение данных по указанному в ключе ``base`` узлу;"
            "1 - поиск среди непосредственных потомков указанного в ``base`` узла;"
            "2 - поиск по всему дереву, начиная с указанного в ``base`` узла."
        )
    )
    filter: dict | None = Field(
         None,
         title=(
            "Словарь из атрибутов и их значений, из "
            "которых формируется фильтр для поиска."
         ),
         description=(
            "Значения одного атрибута объединяются логической операцией ``ИЛИ``, "
            "затем значения для разных атрибутов объединяются операцией ``И``."
         )
    )
    attributes: list[str] = Field(
        ['cn'],
        title="Список атрибутов.",
        description=(
            "Список атрибутов, значения которых необходимо вернуть "
            "в ответе. По умолчанию - ['.'], то есть все атрибуты "
            "(кроме системных)."
        )
    )
    hierarchy: bool = Field(
        False,
        title="Возвращать результат в виде иерархии.",
        description=(
            "По умолчанию = ``False``. В случае, если = ``True``, "
            "то результат возвращается в виде иерархии."
        )
    )
    getParent: bool = Field(
        False,
        title="Возвращать id родительского узла.",
        description=("По умолчанию = ``False``.")
    )

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: Any) -> Any:
        return valid_uuid_for_read(v)
    #validate_base = validator('base', allow_reuse=True)(valid_base)

class NodeCreateResult(BaseModel):
    """Результат выполнения команды создания узла.
    """
    # https://giters.com/pydantic/pydantic/issues/6322
    model_config = ConfigDict(protected_namespaces=())

    id: Union[str, None]

class OneNodeInReadResult(BaseModel):
    # https://giters.com/pydantic/pydantic/issues/6322
    model_config = ConfigDict(protected_namespaces=())

    id: str = Field(title="Id узла.")
    dn: str | None = Field(None, title="DN узла.")
    parentId: str | None = Field(None, title="Id родительского узла.")
    attributes: dict = Field(title="Атрибуты узла")
    children: list[dict] | None = Field(
        None,
        title="Список дочерних узлов"
    )

class NodeReadResult(BaseModel):
    # https://giters.com/pydantic/pydantic/issues/6322
    model_config = ConfigDict(protected_namespaces=())

    data: list[OneNodeInReadResult] = Field(title="Список узлов")

class APICRUDSvc(BaseSvc):
    """
    Правила отсылки сообщений: все сообщения отсылаются с одним, указанным в конфигурации routing_key, так как:
    1) все сообщения этого сервиса нужны только сервису model_crud
    2) команды чтения/обновления/удаления могут применяться к группам экземпляров
    """
    def __init__(self, settings: APICRUDSettings, *args, **kwargs):
        super().__init__(settings, *args, **kwargs)

        self.api_version = settings.api_version

    def _set_handlers(self):
        self._handlers = {
            f"{self._config.hierarchy['class']}.api_crud_client.create.*": self._create,
            f"{self._config.hierarchy['class']}.api_crud_client.read.*": self._read,
            f"{self._config.hierarchy['class']}.api_crud_client.update.*": self._update,
            f"{self._config.hierarchy['class']}.api_crud_client.delete.*": self._delete,
        }

    async def _create(self, payload: NodeCreate | None, routing_key: str | None = None) -> dict | bool | None:
        await authorize_action(
            f"{self._config.hierarchy['class']}.create",
            payload=payload.model_dump() if payload is not None else {},
        )
        body = {}

        if not (payload is None):
            body = payload.model_dump()

        return await self._post_message(
            mes=body,
            reply=True,
            routing_key=f"{self._config.hierarchy['class']}.api_crud.create"
        )

    async def _read(self, payload: NodeRead, routing_key: str | None = None) -> dict | bool | None:
        await authorize_action(
            f"{self._config.hierarchy['class']}.read",
            resource={
                "ids": payload.id,
                "base": payload.base,
                "scope": payload.scope,
                "filter": payload.filter,
            },
            payload=payload.model_dump(),
        )
        # костыль для Grafana
        # TODO: избавиться
        if payload.id == "":
            attrs = {attr:[None] for attr in payload.attributes}
            return {
                "data": [
                    {
                        "id": "",
                        "attributes": attrs
                    }
                ]
            }

        body = payload.model_dump()

        return await self._post_message(
            mes=body,
            reply=True,
            routing_key=f"{self._config.hierarchy['class']}.api_crud.read.*"
        )

    async def _update(self, payload: dict, routing_key: str | None = None) -> dict | bool | None:
        await authorize_action(
            f"{self._config.hierarchy['class']}.update",
            resource={"id": payload.get("id"), "parentId": payload.get("parentId")},
            payload=payload,
        )
        res = await self._post_message(
            mes=payload,
            reply=True,
            routing_key=f"{self._config.hierarchy['class']}.api_crud.update.{payload['id']}"
        )

        return res

    async def _delete(self, payload: NodeDelete, routing_key: str | None = None) -> dict | bool | None:
        """Удаление узлов в иерархии.
        """
        await authorize_action(
            f"{self._config.hierarchy['class']}.delete",
            resource={"ids": payload.id},
            payload=payload.model_dump(),
        )
        body = payload.model_dump()

        return await self._post_message(
            mes=body,
            reply=True,
            routing_key=f"{self._config.hierarchy['class']}.api_crud.delete.{body['id']}"
        )

    async def api_get_read(self, request_model: NodeRead, q: str | None, payload: NodeRead | None):
        if (q is None or q.strip() == "") and payload is None:
            q = "{}"
        if q:
            try:
                json.loads(q)
            except Exception as ex:
                err = {"code": 500, "message": f"Ошибка чтения: {ex}"}
                self._logger.exception(err)
                return {"error": err}
            try:
                p = request_model.model_validate_json(q)
            except Exception as ex:
                err = {"code": 500, "message": f"Ошибка чтения: {ex}"}
                self._logger.exception(err)
                return {"error": err}
        elif payload:
            p = payload

        return await self._read(p)
