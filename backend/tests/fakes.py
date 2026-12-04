"""In-memory async MongoDB and Redis test doubles for fast deterministic API tests."""

from copy import deepcopy
from typing import Any


class FakeCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs

    def sort(self, key: str, direction: int = 1) -> "FakeCursor":
        self._docs.sort(key=lambda d: d.get(key) or 0, reverse=(direction < 0))
        return self

    def skip(self, count: int) -> "FakeCursor":
        self._docs = self._docs[count:]
        return self

    def limit(self, count: int) -> "FakeCursor":
        self._docs = self._docs[:count]
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        if length is None:
            return [deepcopy(d) for d in self._docs]
        return [deepcopy(d) for d in self._docs[:length]]


def _matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, expected in query.items():
        if key == "$or":
            if not any(_matches(doc, sub) for sub in expected):
                return False
            continue
        actual = doc.get(key)
        if isinstance(expected, dict):
            if "$in" in expected:
                vals = expected["$in"]
                if isinstance(actual, list):
                    if not any(a in vals for a in actual):
                        return False
                elif actual not in vals:
                    return False
            if "$gte" in expected and (actual is None or actual < expected["$gte"]):
                return False
            if "$lte" in expected and (actual is None or actual > expected["$lte"]):
                return False
            continue
        if isinstance(actual, list) and not isinstance(expected, list):
            if expected not in actual:
                return False
        elif actual != expected:
            return False
    return True


class FakeCollection:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        for doc in self.docs:
            if _matches(doc, query):
                return deepcopy(doc)
        return None

    def find(self, query: dict[str, Any] | None = None) -> FakeCursor:
        q = query or {}
        matched = [deepcopy(d) for d in self.docs if _matches(d, q)]
        return FakeCursor(matched)

    async def insert_one(self, doc: dict[str, Any]) -> None:
        self.docs.append(deepcopy(doc))

    async def insert_many(self, docs: list[dict[str, Any]]) -> None:
        for doc in docs:
            self.docs.append(deepcopy(doc))

    async def update_one(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
    ) -> Any:
        for idx, doc in enumerate(self.docs):
            if _matches(doc, query):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = deepcopy(v)
                if "$inc" in update:
                    for k, v in update["$inc"].items():
                        doc[k] = doc.get(k, 0) + v
                if "$push" in update:
                    for k, v in update["$push"].items():
                        doc.setdefault(k, []).append(deepcopy(v))
                if "$pull" in update:
                    for k, v in update["$pull"].items():
                        if k in doc and isinstance(doc[k], list):
                            doc[k] = [x for x in doc[k] if x != v]
                self.docs[idx] = doc
                return type("UpdateResult", (), {"matched_count": 1, "modified_count": 1})()
        return type("UpdateResult", (), {"matched_count": 0, "modified_count": 0})()

    async def count_documents(self, query: dict[str, Any] | None = None) -> int:
        q = query or {}
        return sum(1 for d in self.docs if _matches(d, q))


class FakeDatabase:
    def __init__(self) -> None:
        self.users = FakeCollection()
        self.teams = FakeCollection()
        self.tournaments = FakeCollection()
        self.matches = FakeCollection()
        self.payments = FakeCollection()
        self.notifications = FakeCollection()
        self.audit_logs = FakeCollection()
        self.rating_history = FakeCollection()


class FakePipeline:
    def __init__(self, redis: "FakeRedis") -> None:
        self._redis = redis
        self._ops: list[tuple[str, tuple[Any, ...]]] = []

    def zremrangebyscore(self, key: str, min_s: float, max_s: float) -> None:
        self._ops.append(("zrem", (key, min_s, max_s)))

    def zcard(self, key: str) -> None:
        self._ops.append(("zcard", (key,)))

    def zadd(self, key: str, mapping: dict[str, float]) -> None:
        self._ops.append(("zadd", (key, mapping)))

    def expire(self, key: str, ttl: int) -> None:
        self._ops.append(("expire", (key, ttl)))

    async def execute(self) -> list[Any]:
        out: list[Any] = []
        for op, args in self._ops:
            if op == "zrem":
                key, min_s, max_s = args
                z = self._redis.zsets.setdefault(key, {})
                removed = [m for m, s in z.items() if min_s <= s <= max_s]
                for m in removed:
                    del z[m]
                out.append(len(removed))
            elif op == "zcard":
                (key,) = args
                out.append(len(self._redis.zsets.get(key, {})))
            elif op == "zadd":
                key, mapping = args
                z = self._redis.zsets.setdefault(key, {})
                z.update(mapping)
                out.append(len(mapping))
            elif op == "expire":
                out.append(True)
        self._ops.clear()
        return out


class FakeRedis:
    def __init__(self) -> None:
        self.kv: dict[str, str] = {}
        self.zsets: dict[str, dict[str, float]] = {}
        self.published: list[tuple[str, str]] = []

    async def set(self, key: str, value: str, ex: int | None = None) -> None:  # noqa: ARG002
        self.kv[key] = value

    async def get(self, key: str) -> str | None:
        return self.kv.get(key)

    async def delete(self, key: str) -> None:
        self.kv.pop(key, None)

    async def publish(self, channel: str, message: str) -> int:
        self.published.append((channel, message))
        return 1

    def pipeline(self) -> FakePipeline:
        return FakePipeline(self)
