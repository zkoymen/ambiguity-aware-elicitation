"""Load config.toml and resolve model aliases to providers."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "config.toml"


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    api_key_env: str

    def api_key(self) -> str:
        key = os.environ.get(self.api_key_env, "").strip()
        if not key:
            raise RuntimeError(
                f"{self.api_key_env} is not set. Copy .env.example to .env and fill it in, "
                "or run with --mock."
            )
        return key


@dataclass(frozen=True)
class Model:
    alias: str
    provider: str
    name: str


@dataclass(frozen=True)
class Config:
    providers: dict[str, Provider]
    models: dict[str, Model]
    roles: dict[str, str]
    sampling: dict[str, float]
    budget: dict[str, float]
    benchmark: dict
    path: Path = field(default=DEFAULT_CONFIG)

    def model(self, alias: str) -> Model:
        try:
            return self.models[alias]
        except KeyError:
            raise KeyError(f"Unknown model alias {alias!r}; known: {sorted(self.models)}") from None

    def role_model(self, role: str) -> Model:
        return self.model(self.roles[role])


def load_config(path: Path | None = None) -> Config:
    path = Path(path) if path else DEFAULT_CONFIG
    with path.open("rb") as handle:
        raw = tomllib.load(handle)

    providers = {
        name: Provider(name=name, base_url=spec["base_url"], api_key_env=spec["api_key_env"])
        for name, spec in raw["providers"].items()
    }
    models = {
        alias: Model(alias=alias, provider=spec["provider"], name=spec["name"])
        for alias, spec in raw["models"].items()
    }
    for model in models.values():
        if model.provider not in providers:
            raise ValueError(f"Model {model.alias} uses unknown provider {model.provider}")

    return Config(
        providers=providers,
        models=models,
        roles=dict(raw["roles"]),
        sampling={k: float(v) for k, v in raw["sampling"].items()},
        budget={k: float(v) for k, v in raw["budget"].items()},
        benchmark=dict(raw["benchmark"]),
        path=path,
    )
