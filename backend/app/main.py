"""Thin FastAPI backend + optional single-origin PWA static hosting (DPDP privacy-by-design)."""

from __future__ import annotations

import hmac
import json
import logging
import os
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from app.config import Settings, is_anthropic_active, is_hybrid_active, load_settings
from app.hybrid import run_hybrid_triage_pipeline
from app.image_utils import ImageValidationError, PreparedImage, sanitize_and_prepare_image
from app.openbsp import (
    OpenBSPHttpClient,
    OpenBSPSessionStore,
    OpenBSPWebhookPayload,
    OutboundMessenger,
    extract_bearer_or_secret,
    handle_openbsp_event,
    verify_webhook_secret,
)
from app.pipeline import run_triage_pipeline
from app.rate_limit import DailyQuotaGuard, InMemoryRateLimiter, build_rate_limiter
from app.schemas import SkinTriageResult, UserContext
from app.taxonomy import TAXONOMY_ITEMS
from app.vlm_adapter import (
    VLMAdapter,
    VLMProviderError,
    build_step1_adapter,
    build_vlm_adapter,
)

logger = logging.getLogger("dermacortex.api")
__all__ = ["InMemoryRateLimiter", "create_app", "app"]


async def _read_upload_bounded(upload: UploadFile, max_bytes: int) -> bytes:
    """Read multipart upload in chunks so oversized payloads fail before exhausting memory."""
    chunks: list[bytes] = []
    total = 0
    chunk_size = 64 * 1024
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=(
                    f"Image exceeds the {max_bytes // (1024 * 1024)} MB upload cap. "
                    "Please compress or resize before uploading."
                ),
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _resolve_client_key(request: Request, trust_proxy_headers: bool) -> str:
    if trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "").strip()
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class AccessCodeCheckRequest(BaseModel):
    code: str = Field(default="", max_length=128)


def _check_access_code(provided: str, expected: str) -> bool:
    if not expected:
        return True
    return hmac.compare_digest(provided.strip().encode("utf-8"), expected.encode("utf-8"))


def _resolve_frontend_dist() -> Path | None:
    explicit = os.getenv("FRONTEND_DIST_DIR", "").strip()
    candidates = [
        Path(explicit) if explicit else None,
        Path(__file__).resolve().parents[2] / "frontend" / "dist",
    ]
    for path in candidates:
        if path is not None and (path / "index.html").is_file():
            return path.resolve()
    return None


def create_app(
    *,
    settings: Settings | None = None,
    adapter: VLMAdapter | None = None,
    step1_adapter: VLMAdapter | None = None,
    frontend_dist: Path | None = None,
    openbsp_messenger: OutboundMessenger | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    custom_adapters_injected = adapter is not None or step1_adapter is not None
    gemini_vlm = adapter or build_vlm_adapter(cfg)
    gemini_step1 = step1_adapter or (adapter if adapter is not None else build_step1_adapter(cfg))

    def _active_adapters() -> tuple[VLMAdapter, VLMAdapter]:
        if custom_adapters_injected:
            return gemini_vlm, gemini_step1
        if is_anthropic_active(cfg):
            from app.anthropic_adapter import AnthropicVLMAdapter

            s1 = AnthropicVLMAdapter(
                cfg, model_override=cfg.anthropic_step1_model or cfg.anthropic_model
            )
            s2 = AnthropicVLMAdapter(cfg)
            return s2, s1
        return gemini_vlm, gemini_step1
    limiter = build_rate_limiter(
        redis_url=cfg.redis_url,
        max_requests=cfg.rate_limit_requests_per_minute,
    )
    daily_quota = DailyQuotaGuard(max_daily_scans=cfg.max_daily_scans)
    openbsp_sessions = OpenBSPSessionStore(ttl_seconds=cfg.openbsp_session_ttl_seconds)
    dist_dir = frontend_dist if frontend_dist is not None else _resolve_frontend_dist()

    app = FastAPI(
        title="DermaCortex Skin Triage POC API",
        version="0.2.0",
        description=(
            "Non-diagnostic visual skin observations and educational considerations API + PWA. "
            "Processes images strictly in memory and discards them after inference."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Demo-Code"],
    )

    @app.middleware("http")
    async def security_and_privacy_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        path = request.url.path
        if path.startswith(("/api/", "/analyze", "/auth/", "/health", "/taxonomy", "/integrations/")) or path in {
            "/sw.js",
            "/manifest.webmanifest",
            "/registerSW.js",
        }:
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
        elif path.startswith("/assets/"):
            response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    api = APIRouter()

    @api.get("/health")
    async def health() -> dict[str, object]:
        hybrid_on = (not custom_adapters_injected) and is_hybrid_active(cfg)
        active_vlm, active_s1 = _active_adapters()
        return {
            "status": "ok",
            "provider": "hybrid" if hybrid_on else active_vlm.provider_name,
            "model": (
                f"hybrid:{cfg.vlm_model}+{cfg.anthropic_model}"
                if hybrid_on
                else active_vlm.model_name
            ),
            "step1_model": (
                cfg.vlm_step1_model or cfg.vlm_model
                if hybrid_on
                else active_s1.model_name
            ),
            "hybrid_enabled": cfg.hybrid_enabled,
            "hybrid_active": hybrid_on,
            "service_tier": cfg.vlm_service_tier,
            "structured_output_mode": cfg.vlm_structured_output_mode,
            "always_escalate_step2": cfg.vlm_always_escalate_step2,
            "anthropic_enabled": cfg.anthropic_enabled,
            "anthropic_active": is_anthropic_active(cfg),
            "anthropic_until_date": cfg.anthropic_until_date,
            "fallback_provider": cfg.vlm_provider,
            "taxonomy_count": len(TAXONOMY_ITEMS),
            "max_upload_bytes": cfg.max_upload_bytes,
            "in_memory_only": True,
            "access_code_required": bool(cfg.demo_access_code),
            "daily_scans_remaining": daily_quota.remaining(),
            "max_daily_scans": cfg.max_daily_scans,
            "openbsp_enabled": cfg.openbsp_enabled,
        }

    @api.post("/auth/verify")
    async def verify_demo_code(
        request: Request,
        payload: AccessCodeCheckRequest,
    ) -> dict[str, bool]:
        client_key = _resolve_client_key(request, cfg.trust_proxy_headers)
        allowed, retry_after = limiter.allow(client_key)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many attempts. Please wait briefly before retrying.",
                headers={"Retry-After": str(retry_after)},
            )
        if not _check_access_code(payload.code, cfg.demo_access_code):
            logger.warning("auth_verify_failed client=%s", client_key)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid demo access code.",
            )
        return {"ok": True}

    @api.get("/taxonomy")
    async def get_taxonomy() -> dict[str, object]:
        return {
            "schema_version": "2.0.0",
            "categories": [
                {
                    "category_id": item.category_id,
                    "display_label": item.display_label,
                    "typical_visual_cues": item.typical_visual_cues,
                }
                for item in TAXONOMY_ITEMS
            ],
        }

    @api.post("/analyze", response_model=SkinTriageResult)
    async def analyze_skin_photo(
        request: Request,
        image: Annotated[
            UploadFile, File(description="Primary JPEG, PNG, WebP, or HEIC photo (max 3 MB).")
        ],
        context_json: Annotated[
            str, Form(description="Serialized UserContext JSON.")
        ],
        extra_images: Annotated[
            list[UploadFile] | None,
            File(description="Optional 1-2 additional angle photos (each max 3 MB)."),
        ] = None,
    ) -> SkinTriageResult:
        client_key = _resolve_client_key(request, cfg.trust_proxy_headers)
        allowed, retry_after = limiter.allow(client_key)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait briefly before retrying.",
                headers={"Retry-After": str(retry_after)},
            )

        if cfg.demo_access_code:
            provided_code = request.headers.get("x-demo-code", "")
            if not _check_access_code(provided_code, cfg.demo_access_code):
                logger.warning("analyze_unauthorized client=%s", client_key)
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Valid demo access code required.",
                )

        req_id = uuid.uuid4().hex[:12]

        try:
            raw_ctx = json.loads(context_json)
            context = UserContext.model_validate(raw_ctx)
        except (ValueError, ValidationError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid context_json payload: {exc}",
            ) from exc

        if not context.consent_accepted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Explicit user consent is required before processing an image.",
            )

        content_type = (image.content_type or "").lower()
        if content_type and not content_type.startswith("image/"):
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Expected an image upload, received {content_type!r}.",
            )

        raw_bytes = await _read_upload_bounded(image, cfg.max_upload_bytes)
        await image.close()

        try:
            prepared = sanitize_and_prepare_image(
                raw_bytes,
                max_upload_bytes=cfg.max_upload_bytes,
            )
        except ImageValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        finally:
            del raw_bytes

        extra_prepared: list[PreparedImage] = []
        for extra_upload in (extra_images or [])[:2]:
            extra_type = (extra_upload.content_type or "").lower()
            if extra_type and not extra_type.startswith("image/"):
                await extra_upload.close()
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"Expected an image upload, received {extra_type!r}.",
                )
            extra_bytes = await _read_upload_bounded(extra_upload, cfg.max_upload_bytes)
            await extra_upload.close()
            try:
                extra_prepared.append(
                    sanitize_and_prepare_image(
                        extra_bytes,
                        max_upload_bytes=cfg.max_upload_bytes,
                    )
                )
            except ImageValidationError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                ) from exc
            finally:
                del extra_bytes

        if not daily_quota.try_consume():
            logger.warning("daily_quota_reached request_id=%s", req_id)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Daily demo scan limit reached. Please try again tomorrow.",
            )

        try:
            if (not custom_adapters_injected) and is_hybrid_active(cfg):
                from app.anthropic_adapter import AnthropicVLMAdapter
                from app.vlm_adapter import OpenAICompatibleVLMAdapter

                result = await run_hybrid_triage_pipeline(
                    prepared_image=prepared,
                    extra_images=tuple(extra_prepared),
                    context=context,
                    step1_lite=OpenAICompatibleVLMAdapter(
                        cfg, model_override=cfg.vlm_step1_model or cfg.vlm_model
                    ),
                    gemini_primary=OpenAICompatibleVLMAdapter(cfg),
                    opus_second_opinion=AnthropicVLMAdapter(cfg),
                    settings=cfg,
                    request_id=req_id,
                )
            else:
                active_vlm, active_s1 = _active_adapters()
                result = await run_triage_pipeline(
                    prepared_image=prepared,
                    extra_images=tuple(extra_prepared),
                    context=context,
                    adapter=active_vlm,
                    step1_adapter=active_s1,
                    settings=cfg,
                    request_id=req_id,
                )
        except VLMProviderError as exc:
            logger.error("analyze_failed request_id=%s error=%s", req_id, exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Vision analysis service could not return a valid structured response.",
            ) from exc
        finally:
            del prepared
            extra_prepared.clear()

        logger.info(
            "analyze_ok request_id=%s provider=%s tier=%s images=%d quality=%s urgency=%s red_flags=%d latency_ms=%d",
            req_id,
            result.meta.pipeline_provider,
            result.meta.service_tier,
            result.meta.image_count,
            result.image_quality.status,
            result.urgency_level,
            len(result.red_flags_detected),
            result.meta.total_latency_ms,
        )
        return result

    @api.post("/integrations/openbsp/webhook")
    async def openbsp_webhook(
        request: Request,
        payload: OpenBSPWebhookPayload,
    ) -> dict[str, object]:
        if not cfg.openbsp_enabled:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OpenBSP integration is disabled.",
            )
        provided_secret = extract_bearer_or_secret(
            request.headers.get("authorization", ""),
            request.headers.get("x-openbsp-secret", ""),
        )
        if not verify_webhook_secret(provided_secret, cfg.openbsp_webhook_secret):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid OpenBSP webhook secret.",
            )
        messenger: OutboundMessenger = openbsp_messenger or OpenBSPHttpClient(
            base_url=cfg.openbsp_base_url,
            supabase_anon_key=cfg.openbsp_supabase_anon_key,
            api_key=cfg.openbsp_api_key,
        )

        async def _run_triage(prepared: PreparedImage, ctx: UserContext) -> SkinTriageResult:
            req_id = uuid.uuid4().hex[:12]
            if (not custom_adapters_injected) and is_hybrid_active(cfg):
                from app.anthropic_adapter import AnthropicVLMAdapter
                from app.vlm_adapter import OpenAICompatibleVLMAdapter

                return await run_hybrid_triage_pipeline(
                    prepared_image=prepared,
                    context=ctx,
                    step1_lite=OpenAICompatibleVLMAdapter(
                        cfg, model_override=cfg.vlm_step1_model or cfg.vlm_model
                    ),
                    gemini_primary=OpenAICompatibleVLMAdapter(cfg),
                    opus_second_opinion=AnthropicVLMAdapter(cfg),
                    settings=cfg,
                    request_id=req_id,
                )
            active_vlm, active_s1 = _active_adapters()
            return await run_triage_pipeline(
                prepared_image=prepared,
                context=ctx,
                adapter=active_vlm,
                step1_adapter=active_s1,
                settings=cfg,
                request_id=req_id,
            )

        return await handle_openbsp_event(
            event=payload,
            sessions=openbsp_sessions,
            messenger=messenger,
            run_triage=_run_triage,
            max_upload_bytes=cfg.max_upload_bytes,
            consume_daily_quota=daily_quota.try_consume,
        )

    # Mount API at both root (split frontend/backend deploy) and /api (single-origin PWA deploy)
    app.include_router(api)
    app.include_router(api, prefix="/api")

    if dist_dir is not None and (dist_dir / "index.html").is_file():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_pwa(full_path: str) -> Response:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
            if full_path:
                candidate = (dist_dir / full_path).resolve()
                # Prevent path traversal outside frontend/dist
                if candidate.is_relative_to(dist_dir) and candidate.is_file():
                    return FileResponse(candidate)
            return FileResponse(dist_dir / "index.html")

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled API error: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error. Please retry."},
        )

    return app


app = create_app()
