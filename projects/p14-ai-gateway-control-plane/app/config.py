"""Load and validate the control-plane config. A bad config stops start-up (fail closed)."""
from __future__ import annotations

import hashlib
import tomllib
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from pathlib import Path

from .models import DATA_CLASSES

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "gateway.toml"
STRATEGIES = ("cost", "latency", "balanced", "quality")


class ConfigError(ValueError):
    pass


def _ceil(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


@dataclass(frozen=True)
class Model:
    name: str
    provider: str
    hosting: str
    regions: tuple[str, ...]
    tier: int
    max_data_class: str
    context_tokens: int
    price_in: Decimal                 # USD per million tokens == micro-USD per token
    price_out: Decimal
    base_ms: int
    ms_per_output_token: float
    timeout_ms: int

    def input_cost(self, tokens: int) -> int:
        """Integer micro-USD, rounded up. Integers keep budget arithmetic exact."""
        return _ceil(self.price_in * tokens)

    def output_cost(self, tokens: int) -> int:
        return _ceil(self.price_out * tokens)

    def expected_ms(self, output_tokens: int) -> int:
        return int(self.base_ms + self.ms_per_output_token * output_tokens)


@dataclass(frozen=True)
class Tenant:
    name: str
    demo_key: str
    allowed_regions: tuple[str, ...]
    allowed_providers: tuple[str, ...]
    max_data_class: str
    on_pii: str                       # redact | reroute | block
    rpm: int
    daily_budget_usd: Decimal
    strategy: str

    @property
    def budget_micro_usd(self) -> int:
        return int(self.daily_budget_usd * 1_000_000)


@dataclass(frozen=True)
class Task:
    name: str
    min_tier: int
    typical_output_tokens: int


@dataclass(frozen=True)
class Settings:
    policy_version: str
    max_attempts: int
    deadline_ms: int
    fallback_enabled: bool
    cache_enabled: bool
    cache_ttl_s: int
    cache_max_entries: int
    cache_max_data_class: str
    breaker_enabled: bool
    breaker_failure_threshold: int
    breaker_open_s: int
    simulated_overhead_ms: int


@dataclass(frozen=True)
class Config:
    settings: Settings
    weights: dict[str, float]
    tasks: dict[str, Task]
    models: dict[str, Model]
    tenants: dict[str, Tenant]


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise ConfigError(message)


def parse_config(raw: bytes) -> Config:
    try:
        data = tomllib.loads(raw.decode("utf-8"), parse_float=Decimal)
        settings = dict(data["gateway"])
        # The digest ties each audit record to the exact config that produced the decision.
        digest = hashlib.sha256(raw).hexdigest()[:12]
        settings["policy_version"] = f"{settings['policy_version']}+{digest}"
        models = {
            name: Model(name=name, **{
                **m, "regions": tuple(m["regions"]),
                "price_in": Decimal(m["price_in"]), "price_out": Decimal(m["price_out"]),
                "ms_per_output_token": float(m["ms_per_output_token"]),
            }) for name, m in data["models"].items()
        }
        tenants = {
            name: Tenant(name=name, **{
                **t, "allowed_regions": tuple(t["allowed_regions"]),
                "allowed_providers": tuple(t["allowed_providers"]),
                "daily_budget_usd": Decimal(t["daily_budget_usd"]),
            }) for name, t in data["tenants"].items()
        }
        cfg = Config(
            settings=Settings(**settings),
            weights={k: float(v) for k, v in data["weights"].items()},
            tasks={name: Task(name=name, **t) for name, t in data["tasks"].items()},
            models=models, tenants=tenants,
        )
    except (KeyError, TypeError, ArithmeticError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"malformed config: {exc!r}") from exc
    validate(cfg)
    return cfg


def load_config(path: Path = DEFAULT_CONFIG) -> Config:
    return parse_config(Path(path).read_bytes())


def validate(cfg: Config) -> None:
    s = cfg.settings
    _require(s.max_attempts >= 1 and s.deadline_ms > 0, "max_attempts and deadline_ms must be positive")
    _require(s.breaker_failure_threshold >= 1, "breaker_failure_threshold must be at least 1")
    _require(s.cache_max_data_class in DATA_CLASSES, "unknown cache_max_data_class")
    _require(set(cfg.weights) == {"cost", "latency", "quality"}, "weights must be cost, latency, quality")
    providers = {m.provider for m in cfg.models.values()}
    for m in cfg.models.values():
        _require(m.max_data_class in DATA_CLASSES, f"{m.name}: unknown data class")
        _require(m.price_in >= 0 and m.price_out >= 0, f"{m.name}: negative price")
        _require(1 <= m.tier <= 5 and m.timeout_ms > 0, f"{m.name}: bad tier or timeout")
        _require(m.hosting in ("external", "self_hosted"), f"{m.name}: unknown hosting")
        _require(m.max_data_class != "restricted" or m.hosting == "self_hosted",
                 f"{m.name}: restricted data requires a self-hosted model")
    keys = [t.demo_key for t in cfg.tenants.values()]
    _require(len(keys) == len(set(keys)), "tenant keys must be unique")
    for t in cfg.tenants.values():
        _require(t.max_data_class in DATA_CLASSES, f"{t.name}: unknown data class")
        _require(set(t.allowed_providers) <= providers, f"{t.name}: unknown provider")
        _require(bool(t.allowed_regions), f"{t.name}: no allowed region")
        _require(t.strategy in STRATEGIES, f"{t.name}: unknown strategy")
        _require(t.on_pii in ("redact", "reroute", "block"), f"{t.name}: unknown on_pii action")
        _require(t.rpm >= 1 and t.daily_budget_usd >= 0, f"{t.name}: bad rpm or budget")
