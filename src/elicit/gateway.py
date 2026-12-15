"""Single entry point for every model call.

All components (our agent, the baseline interviewer, the user simulator and the
benchmark's evaluation scripts) reach the providers through a Gateway. It

* maps model aliases from config.toml to a provider, a model name and the request
  options that keep reasoning/thinking switched off,
* caches responses on disk, so repeating an analysis never pays twice,
* records token usage and cost per call, and
* refuses to start a call once a provider's spending cap has been reached.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openai import OpenAI
from openai.types.chat import ChatCompletion

from .config import Config, Model, REPO_ROOT
from .pricing import call_cost

DEFAULT_DB = REPO_ROOT / ".cache" / "gateway.sqlite"

# Request options that change the response and therefore belong in the cache key.
_KEYED_OPTIONS = (
    "temperature",
    "top_p",
    "max_tokens",
    "max_completion_tokens",
    "response_format",
    "stop",
    "seed",
)

_tag: contextvars.ContextVar[str] = contextvars.ContextVar("gateway_tag", default="")
# Part of the cache key. A retried episode sets a new salt so that a sampled reply
# that broke the protocol is not replayed from the cache.
_salt: contextvars.ContextVar[str] = contextvars.ContextVar("gateway_salt", default="")

MockResponder = Callable[[Model, list[dict[str, Any]], dict[str, Any]], str]


class BudgetExceeded(RuntimeError):
    pass


@contextmanager
def tagged(tag: str):
    """Attribute the calls made inside the block to `tag` in the usage log."""
    token = _tag.set(tag)
    try:
        yield
    finally:
        _tag.reset(token)


@contextmanager
def salted(salt: str):
    token = _salt.set(salt)
    try:
        yield
    finally:
        _salt.reset(token)


class _Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, response TEXT NOT NULL)"
            )
            self._db.execute(
                """CREATE TABLE IF NOT EXISTS calls (
                    id INTEGER PRIMARY KEY,
                    ts TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    tag TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL,
                    cached_tokens INTEGER NOT NULL,
                    cache_write_tokens INTEGER NOT NULL,
                    completion_tokens INTEGER NOT NULL,
                    cost REAL NOT NULL,
                    from_cache INTEGER NOT NULL
                )"""
            )

    def get(self, key: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT response FROM cache WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def put(self, key: str, response: str) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO cache VALUES (?, ?)", (key, response))

    def log(self, **row: Any) -> None:
        with self._lock, self._db:
            self._db.execute(
                """INSERT INTO calls (ts, provider, model, tag, prompt_tokens, cached_tokens,
                   cache_write_tokens, completion_tokens, cost, from_cache)
                   VALUES (:ts, :provider, :model, :tag, :prompt_tokens, :cached_tokens,
                   :cache_write_tokens, :completion_tokens, :cost, :from_cache)""",
                row,
            )

    def spent(self) -> dict[str, float]:
        with self._lock:
            rows = self._db.execute("SELECT provider, SUM(cost) FROM calls GROUP BY provider").fetchall()
        return {provider: float(total or 0.0) for provider, total in rows}

    def summary(self, tag_prefix: str = "") -> list[tuple]:
        with self._lock:
            return self._db.execute(
                """SELECT provider, model, COUNT(*), SUM(from_cache), SUM(prompt_tokens),
                          SUM(cached_tokens), SUM(completion_tokens), SUM(cost)
                   FROM calls WHERE tag LIKE ? GROUP BY provider, model ORDER BY provider, model""",
                (tag_prefix + "%",),
            ).fetchall()


class _Completions:
    """Callers such as the benchmark's judge scripts retry a request whose reply
    failed to parse. A retry must reach the model again rather than the cache, so
    a request repeated on the same client gets its own salt and a larger output
    limit (a reply cut off at the limit is a common cause of broken JSON)."""

    RETRY_MAX_TOKENS = 16384

    def __init__(self, gateway: "Gateway", default_alias: str | None) -> None:
        self._gateway = gateway
        self._default_alias = default_alias
        self._seen: dict[str, int] = {}
        self._lock = threading.Lock()

    def create(self, **kwargs: Any) -> ChatCompletion:
        model = kwargs.pop("model", None) or self._default_alias
        if model is None:
            raise ValueError("No model given and the client has no default alias.")
        messages = kwargs.pop("messages")
        fingerprint = hashlib.sha256(
            json.dumps([model, messages, kwargs], sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        with self._lock:
            repeat = self._seen.get(fingerprint, 0)
            self._seen[fingerprint] = repeat + 1
        if repeat == 0:
            return self._gateway.complete(model, messages, **kwargs)
        if not kwargs.get("max_tokens") and not kwargs.get("max_completion_tokens"):
            kwargs["max_tokens"] = self.RETRY_MAX_TOKENS
        with salted(f"repeat-{repeat}"):
            return self._gateway.complete(model, messages, **kwargs)


class _Chat:
    def __init__(self, completions: _Completions) -> None:
        self.completions = completions


class ClientShim:
    """Duck-types `OpenAI().chat.completions.create` on top of a Gateway."""

    def __init__(self, gateway: "Gateway", default_alias: str | None = None) -> None:
        self.chat = _Chat(_Completions(gateway, default_alias))


class Gateway:
    def __init__(
        self,
        config: Config,
        db_path: Path | None = None,
        mock: MockResponder | None = None,
        use_cache: bool = True,
    ) -> None:
        self.config = config
        self._store = _Store(Path(db_path) if db_path else DEFAULT_DB)
        self._mock = mock
        self._use_cache = use_cache
        self._clients: dict[str, OpenAI] = {}
        self._clients_lock = threading.Lock()

    # -- public API ---------------------------------------------------------

    def client(self, alias: str | None = None) -> ClientShim:
        return ClientShim(self, alias)

    def complete(self, model: str, messages: list[dict[str, Any]], **options: Any) -> ChatCompletion:
        spec = self._resolve(model)
        options = self._normalise(spec, options)
        key = self._cache_key(spec, messages, options)

        if self._use_cache:
            hit = self._store.get(key)
            if hit is not None:
                response = ChatCompletion.model_validate_json(hit)
                self._log(spec, response, cost=0.0, from_cache=True)
                return response

        if self._mock is not None:
            response = self._mock_completion(spec, messages, options)
        else:
            self._check_budget(spec.provider)
            response = self._call(spec, messages, options)

        cost = 0.0 if self._mock is not None else self._cost(spec, response)
        self._log(spec, response, cost=cost, from_cache=False)
        if self._use_cache:
            self._store.put(key, response.model_dump_json())
        return response

    def text(self, model: str, messages: list[dict[str, Any]], **options: Any) -> str:
        content = self.complete(model, messages, **options).choices[0].message.content
        return (content or "").strip()

    def spent(self) -> dict[str, float]:
        return self._store.spent()

    def ensure_budget(self) -> None:
        """Raise BudgetExceeded if any provider has reached its cap."""
        if self._mock is not None:
            return
        for provider in self.config.budget:
            self._check_budget(provider)

    def remaining(self) -> dict[str, float]:
        spent = self.spent()
        return {p: cap - spent.get(p, 0.0) for p, cap in self.config.budget.items()}

    def summary(self, tag_prefix: str = "") -> list[tuple]:
        return self._store.summary(tag_prefix)

    # -- internals ----------------------------------------------------------

    def _resolve(self, model: str) -> Model:
        if model in self.config.models:
            return self.config.models[model]
        for spec in self.config.models.values():
            if spec.name == model:
                return spec
        raise KeyError(f"Model {model!r} is not declared in {self.config.path.name}")

    @staticmethod
    def _normalise(spec: Model, options: dict[str, Any]) -> dict[str, Any]:
        options = {k: v for k, v in options.items() if v is not None}
        options.pop("reasoning_effort", None)
        if spec.provider == "deepseek":
            if "max_completion_tokens" in options:
                options["max_tokens"] = options.pop("max_completion_tokens")
            extra = dict(options.pop("extra_body", None) or {})
            extra["thinking"] = {"type": "disabled"}
            options["extra_body"] = extra
        elif spec.provider == "openai":
            if "max_tokens" in options:
                options["max_completion_tokens"] = options.pop("max_tokens")
            options["reasoning_effort"] = "none"
        return options

    @staticmethod
    def _cache_key(spec: Model, messages: list[dict[str, Any]], options: dict[str, Any]) -> str:
        keyed = {k: options[k] for k in _KEYED_OPTIONS if k in options}
        payload = json.dumps(
            {
                "provider": spec.provider,
                "model": spec.name,
                "messages": messages,
                "options": keyed,
                "salt": _salt.get(),
            },
            sort_keys=True,
            ensure_ascii=False,
            default=str,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _check_budget(self, provider: str) -> None:
        cap = self.config.budget.get(provider)
        if cap is None:
            return
        spent = self._store.spent().get(provider, 0.0)
        if spent >= cap:
            raise BudgetExceeded(
                f"{provider} spending reached ${spent:.2f} of the ${cap:.2f} cap in config.toml"
            )

    def _openai_client(self, provider: str) -> OpenAI:
        with self._clients_lock:
            if provider not in self._clients:
                spec = self.config.providers[provider]
                self._clients[provider] = OpenAI(
                    api_key=spec.api_key(), base_url=spec.base_url, max_retries=5, timeout=180
                )
            return self._clients[provider]

    def _call(self, spec: Model, messages: list[dict[str, Any]], options: dict[str, Any]) -> ChatCompletion:
        client = self._openai_client(spec.provider)
        return client.chat.completions.create(model=spec.name, messages=messages, **options)

    @staticmethod
    def _usage(response: ChatCompletion) -> tuple[int, int, int, int]:
        usage = response.usage
        if usage is None:
            return 0, 0, 0, 0
        prompt = usage.prompt_tokens or 0
        completion = usage.completion_tokens or 0
        details = usage.prompt_tokens_details
        cached = (details.cached_tokens or 0) if details else 0
        written = (getattr(details, "cache_write_tokens", None) or 0) if details else 0
        # DeepSeek reports cache hits in its own field.
        extra = usage.model_extra or {}
        if "prompt_cache_hit_tokens" in extra:
            cached = int(extra["prompt_cache_hit_tokens"] or 0)
        return prompt, cached, written, completion

    def _cost(self, spec: Model, response: ChatCompletion) -> float:
        prompt, cached, written, completion = self._usage(response)
        return call_cost(spec.provider, spec.name, prompt, cached, completion, written)

    def _log(self, spec: Model, response: ChatCompletion, cost: float, from_cache: bool) -> None:
        prompt, cached, written, completion = self._usage(response)
        self._store.log(
            ts=datetime.now(timezone.utc).isoformat(),
            provider=spec.provider,
            model=spec.name,
            tag=_tag.get(),
            prompt_tokens=prompt,
            cached_tokens=cached,
            cache_write_tokens=written,
            completion_tokens=completion,
            cost=cost,
            from_cache=int(from_cache),
        )

    def _mock_completion(
        self, spec: Model, messages: list[dict[str, Any]], options: dict[str, Any]
    ) -> ChatCompletion:
        assert self._mock is not None
        text = self._mock(spec, messages, options)
        return ChatCompletion.model_validate(
            {
                "id": f"mock-{int(time.time() * 1000)}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": spec.name,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": text},
                    }
                ],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            }
        )
