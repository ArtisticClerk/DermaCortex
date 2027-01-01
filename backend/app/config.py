"""Environment-backed configuration with fail-fast validation."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

VLMProviderMode = Literal["mock", "openai_compatible"]
StructuredOutputMode = Literal["json_object", "json_schema"]
ServiceTier = Literal["standard", "flex", "priority"]


def _parse_bool(raw: str, default: bool = False) -> bool:
    value = raw.strip().lower()
    if not value:
        return default
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Invalid boolean setting value: {raw!r}")


def _parse_int(name: str, raw: str, default: int, *, minimum: int = 1) -> int:
    text = raw.strip()
    if not text:
        return default
    try:
        parsed = int(text)
    except ValueError as exc:
        raise ValueError(f"Setting {name} must be an integer, got {raw!r}") from exc
    if parsed < minimum:
        raise ValueError(f"Setting {name} must be >= {minimum}, got {parsed}")
    return parsed


def _parse_float(name: str, raw: str, default: float, *, minimum: float = 0.0) -> float:
    text = raw.strip()
    if not text:
        return default
    try:
        parsed = float(text)
    except ValueError as exc:
        raise ValueError(f"Setting {name} must be a number, got {raw!r}") from exc
    if parsed < minimum:
        raise ValueError(f"Setting {name} must be >= {minimum}, got {parsed}")
    return parsed


def _parse_cors_origins(raw: str) -> tuple[str, ...]:
    items = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    if not items:
        return ("http://localhost:5173", "http://127.0.0.1:5173")
    return tuple(items)


@dataclass(frozen=True, slots=True)
class Settings:
    vlm_provider: VLMProviderMode
    vlm_base_url: str
    vlm_api_key: str
    vlm_model: str
    vlm_input_cost_per_1m: float
    vlm_output_cost_per_1m: float
    vlm_step1_model: str
    vlm_step1_input_cost_per_1m: float
    vlm_step1_output_cost_per_1m: float
    vlm_structured_output_mode: StructuredOutputMode
    vlm_service_tier: ServiceTier
    vlm_max_retries: int
    vlm_send_image_on_escalation: bool
    vlm_always_escalate_step2: bool
    vlm_timeout_seconds: float
    environment: str
    log_level: str
    cors_origins: tuple[str, ...]
    max_upload_bytes: int
    rate_limit_requests_per_minute: int
    trust_proxy_headers: bool
    redis_url: str = ""
    demo_access_code: str = ""
    max_daily_scans: int = 100
    # Path B: Anthropic VLM with date-gated auto-fallback to Gemini after Dec 31, 2026
    anthropic_enabled: bool = True
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-6"
    anthropic_input_cost_per_1m: float = 4.00
    anthropic_output_cost_per_1m: float = 20.00
    anthropic_step1_model: str = "claude-haiku-5-5"
    anthropic_step1_input_cost_per_1m: float = 0.10
    anthropic_step1_output_cost_per_1m: float = 0.50
    anthropic_until_date: str = "2026-12-31"
    vlm_force_provider: str = ""
    hybrid_enabled: bool = True
    # Optional OpenBSP (open-bsp-api) WhatsApp integration (dormant until OPENBSP_ENABLED=true)
    openbsp_enabled: bool = False
    openbsp_base_url: str = ""
    openbsp_supabase_anon_key: str = ""
    openbsp_api_key: str = ""
    openbsp_webhook_secret: str = ""
    openbsp_session_ttl_seconds: int = 1800


def load_settings(*, env_file: Path | None = None) -> Settings:
    """Load and validate application settings from environment variables."""
    if env_file is not None:
        load_dotenv(env_file, override=False)
    else:
        repo_env = Path(__file__).resolve().parents[2] / ".env"
        if repo_env.is_file():
            load_dotenv(repo_env, override=False)

    raw_provider = os.getenv("VLM_PROVIDER", "mock").strip().lower()
    if raw_provider not in {"mock", "openai_compatible"}:
        raise ValueError(
            f"Unsupported VLM_PROVIDER={raw_provider!r}. Expected 'mock' or 'openai_compatible'."
        )
    provider: VLMProviderMode = raw_provider  # type: ignore[assignment]

    base_url = os.getenv(
        "VLM_BASE_URL",
        "https://generativelanguage.googleapis.com/v1beta/openai",
    ).strip().rstrip("/")
    api_key = os.getenv("VLM_API_KEY", "").strip()
    model = os.getenv("VLM_MODEL", "gemini-4-hydrogen").strip()

    if provider == "openai_compatible":
        if not base_url.startswith(("http://", "https://")):
            raise ValueError(
                f"VLM_BASE_URL must start with http:// or https://, got {base_url!r}"
            )
        if not model:
            raise ValueError("VLM_MODEL must be non-empty when VLM_PROVIDER=openai_compatible.")
        is_local = base_url.startswith(
            ("http://localhost", "http://127.0.0.1", "http://host.docker.internal")
        )
        if not api_key and not is_local:
            logger.warning(
                "VLM_API_KEY is empty for non-local endpoint %s; remote requests may fail with 401.",
                base_url,
            )

    raw_output_mode = os.getenv("VLM_STRUCTURED_OUTPUT_MODE", "json_object").strip().lower()
    if raw_output_mode not in {"json_object", "json_schema"}:
        raise ValueError(
            f"Unsupported VLM_STRUCTURED_OUTPUT_MODE={raw_output_mode!r}. "
            "Expected 'json_object' or 'json_schema'."
        )
    structured_output_mode: StructuredOutputMode = raw_output_mode  # type: ignore[assignment]
    raw_service_tier = os.getenv("VLM_SERVICE_TIER", "standard").strip().lower()
    if raw_service_tier not in {"standard", "flex", "priority"}:
        raise ValueError(
            f"Unsupported VLM_SERVICE_TIER={raw_service_tier!r}. "
            "Expected 'standard', 'flex', or 'priority'."
        )
    service_tier: ServiceTier = raw_service_tier  # type: ignore[assignment]
    step1_model = os.getenv("VLM_STEP1_MODEL", "").strip()
    default_timeout = 600.0 if service_tier == "flex" else 35.0
    default_retries = 4 if service_tier == "flex" else 1

    settings = Settings(
        vlm_provider=provider,
        vlm_base_url=base_url,
        vlm_api_key=api_key,
        vlm_model=model,
        vlm_input_cost_per_1m=_parse_float(
            "VLM_INPUT_COST_PER_1M", os.getenv("VLM_INPUT_COST_PER_1M", ""), 1.50
        ),
        vlm_output_cost_per_1m=_parse_float(
            "VLM_OUTPUT_COST_PER_1M", os.getenv("VLM_OUTPUT_COST_PER_1M", ""), 7.50
        ),
        vlm_step1_model=step1_model,
        vlm_step1_input_cost_per_1m=_parse_float(
            "VLM_STEP1_INPUT_COST_PER_1M", os.getenv("VLM_STEP1_INPUT_COST_PER_1M", ""), 0.30
        ),
        vlm_step1_output_cost_per_1m=_parse_float(
            "VLM_STEP1_OUTPUT_COST_PER_1M", os.getenv("VLM_STEP1_OUTPUT_COST_PER_1M", ""), 2.50
        ),
        vlm_structured_output_mode=structured_output_mode,
        vlm_service_tier=service_tier,
        vlm_max_retries=_parse_int(
            "VLM_MAX_RETRIES", os.getenv("VLM_MAX_RETRIES", ""), default_retries, minimum=0
        ),
        vlm_send_image_on_escalation=_parse_bool(
            os.getenv("VLM_SEND_IMAGE_ON_ESCALATION", ""), default=True
        ),
        vlm_always_escalate_step2=_parse_bool(
            os.getenv("VLM_ALWAYS_ESCALATE_STEP2", ""), default=True
        ),
        vlm_timeout_seconds=_parse_float(
            "VLM_TIMEOUT_SECONDS", os.getenv("VLM_TIMEOUT_SECONDS", ""), default_timeout, minimum=1.0
        ),
        environment=os.getenv("ENVIRONMENT", "development").strip() or "development",
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
        cors_origins=_parse_cors_origins(os.getenv("CORS_ORIGINS", "")),
        max_upload_bytes=_parse_int(
            "MAX_UPLOAD_BYTES", os.getenv("MAX_UPLOAD_BYTES", ""), 3 * 1024 * 1024, minimum=64_000
        ),
        rate_limit_requests_per_minute=_parse_int(
            "RATE_LIMIT_REQUESTS_PER_MINUTE",
            os.getenv("RATE_LIMIT_REQUESTS_PER_MINUTE", ""),
            12,
            minimum=1,
        ),
        trust_proxy_headers=_parse_bool(os.getenv("TRUST_PROXY_HEADERS", ""), default=False),
        redis_url=os.getenv("REDIS_URL", "").strip(),
        demo_access_code=os.getenv("DEMO_ACCESS_CODE", "").strip(),
        max_daily_scans=_parse_int(
            "MAX_DAILY_SCANS", os.getenv("MAX_DAILY_SCANS", ""), 100, minimum=1
        ),
        anthropic_enabled=_parse_bool(os.getenv("ANTHROPIC_ENABLED", ""), default=True),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
        anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-opus-5-6").strip() or "claude-opus-5-6",
        anthropic_input_cost_per_1m=_parse_float(
            "ANTHROPIC_INPUT_COST_PER_1M", os.getenv("ANTHROPIC_INPUT_COST_PER_1M", ""), 4.00
        ),
        anthropic_output_cost_per_1m=_parse_float(
            "ANTHROPIC_OUTPUT_COST_PER_1M", os.getenv("ANTHROPIC_OUTPUT_COST_PER_1M", ""), 20.00
        ),
        anthropic_step1_model=os.getenv("ANTHROPIC_STEP1_MODEL", "claude-haiku-5-5").strip(),
        anthropic_step1_input_cost_per_1m=_parse_float(
            "ANTHROPIC_STEP1_INPUT_COST_PER_1M",
            os.getenv("ANTHROPIC_STEP1_INPUT_COST_PER_1M", ""),
            0.10,
        ),
        anthropic_step1_output_cost_per_1m=_parse_float(
            "ANTHROPIC_STEP1_OUTPUT_COST_PER_1M",
            os.getenv("ANTHROPIC_STEP1_OUTPUT_COST_PER_1M", ""),
            0.50,
        ),
        anthropic_until_date=os.getenv("ANTHROPIC_UNTIL_DATE", "2026-12-31").strip(),
        vlm_force_provider=os.getenv("VLM_FORCE_PROVIDER", "").strip().lower(),
        hybrid_enabled=_parse_bool(os.getenv("HYBRID_ENABLED", ""), default=True),
        openbsp_enabled=_parse_bool(os.getenv("OPENBSP_ENABLED", ""), default=False),
        openbsp_base_url=os.getenv("OPENBSP_BASE_URL", "").strip().rstrip("/"),
        openbsp_supabase_anon_key=os.getenv("OPENBSP_SUPABASE_ANON_KEY", "").strip(),
        openbsp_api_key=os.getenv("OPENBSP_API_KEY", "").strip(),
        openbsp_webhook_secret=os.getenv("OPENBSP_WEBHOOK_SECRET", "").strip(),
        openbsp_session_ttl_seconds=_parse_int(
            "OPENBSP_SESSION_TTL_SECONDS",
            os.getenv("OPENBSP_SESSION_TTL_SECONDS", ""),
            1800,
            minimum=60,
        ),
    )
    return settings


def is_anthropic_active(settings: Settings, *, today_utc: date | None = None) -> bool:
    """Return True when Path B (Anthropic) should handle traffic instead of Gemini.

    - Respects explicit VLM_FORCE_PROVIDER='anthropic'|'gemini' override for benchmarking.
    - Requires ANTHROPIC_ENABLED=true and a non-empty ANTHROPIC_API_KEY.
    - Automatically reverts to Gemini after ANTHROPIC_UNTIL_DATE (inclusive UTC date).
    """
    if settings.vlm_force_provider == "anthropic":
        return bool(settings.anthropic_api_key)
    if settings.vlm_force_provider == "gemini":
        return False
    if not settings.anthropic_enabled or not settings.anthropic_api_key:
        return False
    if not settings.anthropic_until_date:
        return True
    try:
        cutoff = date.fromisoformat(settings.anthropic_until_date)
    except ValueError:
        logger.warning(
            "Invalid ANTHROPIC_UNTIL_DATE=%r; falling back to Gemini.",
            settings.anthropic_until_date,
        )
        return False
    current = today_utc or datetime.now(UTC).date()
    return current <= cutoff


def is_hybrid_active(settings: Settings, *, today_utc: date | None = None) -> bool:
    """Return True when the 3-stage selective hybrid (Haiku -> Gemini -> Opus) should run.

    Automatically falls back to pure Gemini after ANTHROPIC_UNTIL_DATE (or if Anthropic key absent),
    and falls back to pure Anthropic if Gemini key is absent.
    """
    if settings.vlm_force_provider in {"gemini", "anthropic"}:
        return False
    if settings.vlm_force_provider == "hybrid":
        return bool(settings.anthropic_api_key and settings.vlm_api_key)
    if not settings.hybrid_enabled:
        return False
    if settings.vlm_provider != "openai_compatible" or not settings.vlm_api_key:
        return False
    return is_anthropic_active(settings, today_utc=today_utc)
