"""
Pure PyMongo Document ODM & Session Adapter for Q-Civic.
Persists all application collections directly into MongoDB (pymongo) with:
  - Atomic integer `id` sequences via `_counters` collection
  - Lazy identity-mapped document relations
  - Full query expression translation (`==`, `!=`, `<`, `<=`, `>`, `>=`, `.in_()`, `.notin_()`, `.is_()`, `.isnot()`, `&`, `|`, `.desc()`, `.asc()`, `.limit()`, `.count()`, `.update()`, `.delete()`)
  - Transactional flush / commit / rollback tracking within a request session
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Type

import numpy as np
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.database import Database


MODEL_REGISTRY: Dict[str, Type["MongoDocument"]] = {}


def _sanitize_bson(val: Any) -> Any:
    """Converts NumPy scalars/arrays and nested structures into pure BSON-safe Python types."""
    if isinstance(val, np.integer):
        return int(val)
    if isinstance(val, np.floating):
        return float(val)
    if isinstance(val, np.bool_):
        return bool(val)
    if isinstance(val, np.ndarray):
        return val.tolist()
    if isinstance(val, dict):
        return {str(k): _sanitize_bson(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_sanitize_bson(v) for v in val]
    return val


class MongoExpr:
    """Composable MongoDB filter expression supporting `&` (AND) and `|` (OR)."""

    def __init__(self, filter_dict: Dict[str, Any]):
        self.filter_dict = filter_dict

    def __and__(self, other: "MongoExpr") -> "MongoExpr":
        return MongoExpr({"$and": [self.filter_dict, other.filter_dict]})

    def __or__(self, other: "MongoExpr") -> "MongoExpr":
        return MongoExpr({"$or": [self.filter_dict, other.filter_dict]})


class MongoField:
    """Class/instance descriptor mapping model attributes to MongoDB filter & sort expressions."""

    def __init__(self, name: str, default: Any = None, nullable: bool = True):
        self.name = name
        self.default = default
        self.nullable = nullable

    def __get__(self, instance: Optional["MongoDocument"], owner: Type["MongoDocument"]) -> Any:
        if instance is None:
            return self
        return instance._data.get(self.name)

    def __set__(self, instance: "MongoDocument", value: Any) -> None:
        instance._set_field(self.name, value)

    def __eq__(self, other: Any) -> MongoExpr:  # type: ignore[override]
        return MongoExpr({self.name: _sanitize_bson(other)})

    def __ne__(self, other: Any) -> MongoExpr:  # type: ignore[override]
        return MongoExpr({self.name: {"$ne": _sanitize_bson(other)}})

    def __lt__(self, other: Any) -> MongoExpr:
        return MongoExpr({self.name: {"$lt": _sanitize_bson(other)}})

    def __le__(self, other: Any) -> MongoExpr:
        return MongoExpr({self.name: {"$lte": _sanitize_bson(other)}})

    def __gt__(self, other: Any) -> MongoExpr:
        return MongoExpr({self.name: {"$gt": _sanitize_bson(other)}})

    def __ge__(self, other: Any) -> MongoExpr:
        return MongoExpr({self.name: {"$gte": _sanitize_bson(other)}})

    def in_(self, values: Iterable[Any]) -> MongoExpr:
        return MongoExpr({self.name: {"$in": [_sanitize_bson(v) for v in values]}})

    def notin_(self, values: Iterable[Any]) -> MongoExpr:
        return MongoExpr({self.name: {"$nin": [_sanitize_bson(v) for v in values]}})

    def is_(self, value: Any) -> MongoExpr:
        if value is None:
            return MongoExpr({self.name: None})
        return MongoExpr({self.name: _sanitize_bson(value)})

    def isnot(self, value: Any) -> MongoExpr:
        if value is None:
            return MongoExpr({self.name: {"$ne": None}})
        return MongoExpr({self.name: {"$ne": _sanitize_bson(value)}})

    def desc(self) -> Tuple[str, int]:
        return (self.name, DESCENDING)

    def asc(self) -> Tuple[str, int]:
        return (self.name, ASCENDING)


class MongoCountExpr:
    def __init__(self, target_cls: Type["MongoDocument"]):
        self.target_cls = target_cls


class _FuncHelper:
    @staticmethod
    def count(field_or_cls: Any) -> MongoCountExpr:
        if isinstance(field_or_cls, MongoField):
            return MongoCountExpr(getattr(field_or_cls, "owner_cls", None))  # type: ignore[arg-type]
        return MongoCountExpr(field_or_cls)


func = _FuncHelper()


class MongoRelation:
    """Lazy relationship descriptor querying MongoDB via the owning document's session."""

    def __init__(
        self,
        target_name: str,
        *,
        local_key: str = "id",
        remote_key: str = "id",
        uselist: bool = False,
    ):
        self.target_name = target_name
        self.local_key = local_key
        self.remote_key = remote_key
        self.uselist = uselist

    def __get__(self, instance: Optional["MongoDocument"], owner: Type["MongoDocument"]) -> Any:
        if instance is None:
            return self
        session = instance._session
        if session is None:
            return [] if self.uselist else None
        local_val = instance._data.get(self.local_key)
        if local_val is None:
            return [] if self.uselist else None
        target_cls = MODEL_REGISTRY[self.target_name]
        remote_field = getattr(target_cls, self.remote_key)
        q = session.query(target_cls).filter(remote_field == local_val)
        return q.all() if self.uselist else q.first()


def relationship(
    target_name: str,
    *,
    local_key: str = "id",
    remote_key: str = "id",
    uselist: bool = False,
    **_ignored: Any,
) -> MongoRelation:
    return MongoRelation(target_name, local_key=local_key, remote_key=remote_key, uselist=uselist)


class MongoDocMeta(type):
    def __new__(mcs, name: str, bases: tuple, namespace: dict):
        cls = super().__new__(mcs, name, bases, namespace)
        if name != "MongoDocument":
            MODEL_REGISTRY[name] = cls  # type: ignore[assignment]
            fields: Dict[str, MongoField] = {}
            for attr_name, attr_val in namespace.items():
                if isinstance(attr_val, MongoField):
                    attr_val.owner_cls = cls  # type: ignore[attr-defined]
                    fields[attr_name] = attr_val
            cls.__mongo_fields__ = fields  # type: ignore[attr-defined]
        return cls


class MongoDocument(metaclass=MongoDocMeta):
    __tablename__: str = ""
    __indexes__: List[Dict[str, Any]] = []
    __onupdate_fields__: Dict[str, Callable[[], Any]] = {}
    __mongo_fields__: Dict[str, MongoField] = {}

    def __init__(self, **kwargs: Any):
        object.__setattr__(self, "_session", None)
        data: Dict[str, Any] = {}
        for fname, field in self.__class__.__mongo_fields__.items():
            if fname in kwargs:
                data[fname] = kwargs[fname]
            else:
                default = field.default
                data[fname] = copy.deepcopy(default()) if callable(default) else copy.deepcopy(default)
        # Preserve any extra keyword fields safely
        for k, v in kwargs.items():
            if k not in data:
                data[k] = v
        object.__setattr__(self, "_data", data)

    def _set_field(self, name: str, value: Any) -> None:
        session: Optional["MongoSession"] = object.__getattribute__(self, "_session")
        if session is not None and self._data.get("id") is not None:
            key = (self.__tablename__, int(self._data["id"]))
            if key not in session._original_snapshots and key not in session._uncommitted_insert_keys:
                session._original_snapshots[key] = copy.deepcopy(self._data)
            session._dirty_objects.add(self)
        self._data[name] = value

    def to_mongo_doc(self) -> Dict[str, Any]:
        return _sanitize_bson(dict(self._data))

    @classmethod
    def from_mongo_doc(cls, doc: Dict[str, Any], session: Optional["MongoSession"] = None) -> "MongoDocument":
        clean = dict(doc)
        clean.pop("_id", None)
        obj = cls(**clean)
        object.__setattr__(obj, "_session", session)
        return obj


class _ProjectedRow:
    """Supports attribute access (row.col) and index access (row[0]) for column projections."""

    def __init__(self, field_name: str, value: Any):
        self._field_name = field_name
        self._value = value
        setattr(self, field_name, value)

    def __getitem__(self, idx: int) -> Any:
        if idx == 0:
            return self._value
        raise IndexError(idx)


class MongoQuery:
    """Query builder backed by a real pymongo Collection and MongoSession identity map."""

    def __init__(self, session: "MongoSession", target: Any):
        self.session = session
        self.projected_field: Optional[str] = None
        if isinstance(target, MongoCountExpr):
            self.is_count = True
            self.model_cls = target.target_cls
        elif isinstance(target, MongoField):
            self.is_count = False
            self.projected_field = target.name
            self.model_cls = getattr(target, "owner_cls")
        else:
            self.is_count = False
            self.model_cls = target
        self._filters: List[Dict[str, Any]] = []
        self._sorts: List[Tuple[str, int]] = []
        self._limit: Optional[int] = None

    def _build_filter(self) -> Dict[str, Any]:
        if not self._filters:
            return {}
        if len(self._filters) == 1:
            return self._filters[0]
        return {"$and": self._filters}

    def filter(self, *exprs: MongoExpr) -> "MongoQuery":
        for ex in exprs:
            if isinstance(ex, MongoExpr):
                self._filters.append(ex.filter_dict)
        return self

    def order_by(self, *orders: Any) -> "MongoQuery":
        for o in orders:
            if isinstance(o, tuple) and len(o) == 2:
                self._sorts.append(o)
            elif isinstance(o, MongoField):
                self._sorts.append((o.name, ASCENDING))
        return self

    def limit(self, n: int) -> "MongoQuery":
        self._limit = int(n)
        return self

    def _hydrate(self, doc: Dict[str, Any]) -> MongoDocument:
        doc_id = int(doc["id"])
        key = (self.model_cls.__tablename__, doc_id)
        cached = self.session._identity_map.get(key)
        if cached is not None:
            return cached
        obj = self.model_cls.from_mongo_doc(doc, session=self.session)
        self.session._identity_map[key] = obj
        return obj

    def all(self) -> List[Any]:
        col = self.session.mongo_db[self.model_cls.__tablename__]
        proj = {self.projected_field: 1, "_id": 0} if self.projected_field else None
        cursor = col.find(self._build_filter(), proj)
        if self._sorts:
            cursor = cursor.sort(self._sorts)
        if self._limit is not None:
            cursor = cursor.limit(self._limit)
        if self.projected_field:
            return [_ProjectedRow(self.projected_field, d.get(self.projected_field)) for d in cursor]
        return [self._hydrate(d) for d in cursor]

    def first(self) -> Optional[Any]:
        col = self.session.mongo_db[self.model_cls.__tablename__]
        proj = {self.projected_field: 1, "_id": 0} if self.projected_field else None
        if self._sorts:
            cursor = col.find(self._build_filter(), proj).sort(self._sorts).limit(1)
            docs = list(cursor)
            if not docs:
                return None
            return _ProjectedRow(self.projected_field, docs[0].get(self.projected_field)) if self.projected_field else self._hydrate(docs[0])
        doc = col.find_one(self._build_filter(), proj)
        if not doc:
            return None
        return _ProjectedRow(self.projected_field, doc.get(self.projected_field)) if self.projected_field else self._hydrate(doc)

    def count(self) -> int:
        col = self.session.mongo_db[self.model_cls.__tablename__]
        return int(col.count_documents(self._build_filter()))

    def scalar(self) -> int:
        return self.count()

    def update(self, values: Dict[str, Any]) -> int:
        col = self.session.mongo_db[self.model_cls.__tablename__]
        flt = self._build_filter()
        clean_vals = _sanitize_bson(values)
        # Keep identity-mapped objects synchronized in memory
        matching = list(col.find(flt, {"id": 1}))
        res = col.update_many(flt, {"$set": clean_vals})
        for d in matching:
            key = (self.model_cls.__tablename__, int(d["id"]))
            cached = self.session._identity_map.get(key)
            if cached is not None:
                for k, v in clean_vals.items():
                    cached._data[k] = v
        return int(res.modified_count)

    def delete(self) -> int:
        col = self.session.mongo_db[self.model_cls.__tablename__]
        flt = self._build_filter()
        matching = list(col.find(flt, {"id": 1}))
        res = col.delete_many(flt)
        for d in matching:
            key = (self.model_cls.__tablename__, int(d["id"]))
            self.session._identity_map.pop(key, None)
        return int(res.deleted_count)


def _next_sequence_id(mongo_db: Database, collection_name: str) -> int:
    doc = mongo_db["_counters"].find_one_and_update(
        {"_id": collection_name},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return int(doc["seq"])


class MongoSession:
    """Request-scoped session orchestrating reads and writes against MongoDB."""

    def __init__(self, mongo_db: Database):
        self.mongo_db = mongo_db
        self._identity_map: Dict[Tuple[str, int], MongoDocument] = {}
        self._new_objects: List[MongoDocument] = []
        self._dirty_objects: set[MongoDocument] = set()
        self._uncommitted_insert_keys: set[Tuple[str, int]] = set()
        self._original_snapshots: Dict[Tuple[str, int], Dict[str, Any]] = {}

    def query(self, target: Any) -> MongoQuery:
        return MongoQuery(self, target)

    def add(self, obj: MongoDocument) -> None:
        object.__setattr__(obj, "_session", self)
        if obj not in self._new_objects:
            self._new_objects.append(obj)

    def add_all(self, objs: Iterable[MongoDocument]) -> None:
        for obj in objs:
            self.add(obj)

    def flush(self) -> None:
        # 1. Insert new objects with atomic integer IDs
        pending_new = list(self._new_objects)
        self._new_objects.clear()
        for obj in pending_new:
            col_name = obj.__tablename__
            if obj._data.get("id") is None:
                obj._data["id"] = _next_sequence_id(self.mongo_db, col_name)
            doc_id = int(obj._data["id"])
            doc = obj.to_mongo_doc()
            self.mongo_db[col_name].replace_one({"id": doc_id}, doc, upsert=True)
            key = (col_name, doc_id)
            self._identity_map[key] = obj
            self._uncommitted_insert_keys.add(key)

        # 2. Persist dirty updates
        pending_dirty = list(self._dirty_objects)
        self._dirty_objects.clear()
        for obj in pending_dirty:
            if obj._data.get("id") is None:
                continue
            for fname, updater in getattr(obj.__class__, "__onupdate_fields__", {}).items():
                obj._data[fname] = updater()
            col_name = obj.__tablename__
            doc_id = int(obj._data["id"])
            doc = obj.to_mongo_doc()
            self.mongo_db[col_name].replace_one({"id": doc_id}, doc, upsert=True)

    def commit(self) -> None:
        self.flush()
        self._uncommitted_insert_keys.clear()
        self._original_snapshots.clear()

    def refresh(self, obj: MongoDocument) -> None:
        if obj._data.get("id") is None:
            return
        doc = self.mongo_db[obj.__tablename__].find_one({"id": int(obj._data["id"])})
        if doc:
            doc.pop("_id", None)
            obj._data.update(doc)
        self._dirty_objects.discard(obj)

    def rollback(self) -> None:
        for col_name, doc_id in list(self._uncommitted_insert_keys):
            self.mongo_db[col_name].delete_one({"id": doc_id})
            self._identity_map.pop((col_name, doc_id), None)
        for (col_name, doc_id), snap in list(self._original_snapshots.items()):
            self.mongo_db[col_name].replace_one({"id": doc_id}, _sanitize_bson(snap), upsert=True)
            cached = self._identity_map.get((col_name, doc_id))
            if cached is not None:
                cached._data = copy.deepcopy(snap)
        self._uncommitted_insert_keys.clear()
        self._original_snapshots.clear()
        self._new_objects.clear()
        self._dirty_objects.clear()

    def close(self) -> None:
        self._new_objects.clear()
        self._dirty_objects.clear()
        self._uncommitted_insert_keys.clear()
        self._original_snapshots.clear()
        self._identity_map.clear()


Session = MongoSession


def ensure_mongo_indexes(mongo_db: Database) -> None:
    """Creates MongoDB indexes across all registered collections."""
    for model_cls in MODEL_REGISTRY.values():
        col_name = getattr(model_cls, "__tablename__", "")
        if not col_name:
            continue
        col = mongo_db[col_name]
        col.create_index([("id", ASCENDING)], unique=True)
        for idx_spec in getattr(model_cls, "__indexes__", []):
            keys = idx_spec["keys"]
            unique = bool(idx_spec.get("unique", False))
            col.create_index(keys, unique=unique)
