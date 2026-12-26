"""Anthropic Messages API VLM adapter (Path B) with prompt caching & fail-fast error guards."""

from __future__ import annotations

import asyncio
import base64
import logging
import time
from typing import Any

import httpx

from app.config import Settings
from app.image_utils import PreparedImage
from app.vlm_adapter import VLMCallResult, VLMProviderError

logger = logging.getLogger(__name__)

ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_API_VERSION = "2023-06-01"


class AnthropicVLMAdapter:
    """Thin REST adapter for Anthropic /v1/messages matching the VLMAdapter protocol."""

    provider_name = "anthropic"

    def __init__(
        self,
        settings: Settings,
        *,
        model_override: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._external_client = client
        self.model_name = (model_override or settings.anthropic_model).strip()

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        image: PreparedImage | None = None,
        extra_images: tuple[PreparedImage, ...] = (),
        schema_hint: dict[str, object] | None = None,
    ) -> VLMCallResult:
        if not self._settings.anthropic_api_key:
            raise VLMProviderError("ANTHROPIC_API_KEY is not configured.")

        headers = {
            "x-api-key": self._settings.anthropic_api_key,
            "anthropic-version": ANTHROPIC_API_VERSION,
            "content-type": "application/json",
        }

        user_content: list[dict[str, Any]] = []
        if image is not None:
            user_content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/jpeg",
                        "data": base64.b64encode(image.jpeg_bytes).decode("ascii"),
                    },
                }
            )
        for extra in extra_images[:2]:
            user_content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/jpeg",
                        "data": base64.b64encode(extra.jpeg_bytes).decode("ascii"),
                    },
                }
            )
        user_content.append(
            {
                "type": "text",
                "text": (
                    f"{user_prompt}\n\n"
                    "Return ONLY the raw JSON object (no markdown fences, no prose before or after)."
                ),
            }
        )

        # Prompt-cache the strictly static system prompt (cuts repeat input token cost ~90-95%).
        # Omit deprecated `temperature` parameter (rejected with HTTP 400 on Claude 5.x models).
        payload: dict[str, Any] = {
            "model": self.model_name,
            "max_tokens": 2048,
            "system": [
                {
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            "messages": [{"role": "user", "content": user_content}],
        }

        max_attempts = max(1, 1 + self._settings.vlm_max_retries)
        total_elapsed_ms = 0
        response: httpx.Response | None = None

        for attempt in range(1, max_attempts + 1):
            started = time.perf_counter()
            try:
                if self._external_client is not None:
                    response = await self._external_client.post(
                        ANTHROPIC_MESSAGES_URL,
                        headers=headers,
                        json=payload,
                        timeout=max(self._settings.vlm_timeout_seconds, 60.0),
                    )
                else:
                    async with httpx.AsyncClient(
                        timeout=max(self._settings.vlm_timeout_seconds, 60.0)
                    ) as client:
                        response = await client.post(
                            ANTHROPIC_MESSAGES_URL, headers=headers, json=payload
                        )
            except httpx.TimeoutException as exc:
                total_elapsed_ms += int((time.perf_counter() - started) * 1000)
                if attempt < max_attempts:
                    delay = min(30.0, 2.0**attempt)
                    logger.warning(
                        "Anthropic timeout (attempt %d/%d, model=%s); retrying in %.1fs.",
                        attempt,
                        max_attempts,
                        self.model_name,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise VLMProviderError("Anthropic request timed out.") from exc
            except httpx.HTTPError as exc:
                raise VLMProviderError(f"Anthropic network error: {exc.__class__.__name__}") from exc

            total_elapsed_ms += int((time.perf_counter() - started) * 1000)

            if response.status_code in {429, 503, 529} and attempt < max_attempts:
                body_lower = response.text.lower()
                if any(
                    term in body_lower
                    for term in ("credit balance", "billing", "spend limit", "usage limit")
                ):
                    logger.error(
                        "Anthropic billing/credit limit reached for model=%s; stopping retries.",
                        self.model_name,
                    )
                    raise VLMProviderError(
                        "Anthropic API credit/spend limit reached."
                    )
                raw_retry_after = response.headers.get("retry-after", "").strip()
                try:
                    delay = min(30.0, max(1.0, float(raw_retry_after)))
                except ValueError:
                    delay = min(30.0, 2.0**attempt)
                logger.warning(
                    "Anthropic HTTP %d (attempt %d/%d, model=%s); retrying in %.1fs.",
                    response.status_code,
                    attempt,
                    max_attempts,
                    self.model_name,
                    delay,
                )
                await asyncio.sleep(delay)
                continue
            break

        assert response is not None
        if response.status_code >= 400:
            logger.error(
                "Anthropic provider returned HTTP %d for model=%s",
                response.status_code,
                self.model_name,
            )
            raise VLMProviderError(f"Anthropic provider returned HTTP {response.status_code}.")

        try:
            body = response.json()
            blocks = body.get("content") or []
            raw_text = "".join(
                str(b.get("text", ""))
                for b in blocks
                if isinstance(b, dict) and b.get("type") == "text"
            )
            usage = body.get("usage") or {}
            in_fresh = int(usage.get("input_tokens", 0))
            cache_write = int(usage.get("cache_creation_input_tokens", 0))
            cache_read = int(usage.get("cache_read_input_tokens", 0))
            out_tok = int(usage.get("output_tokens", 0))
            total_in = in_fresh + cache_write + cache_read
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise VLMProviderError("Malformed response envelope from Anthropic.") from exc

        is_step1 = bool(self._settings.vlm_step1_model or self._settings.anthropic_step1_model) and (
            self.model_name == self._settings.anthropic_step1_model
        )
        in_rate = (
            self._settings.anthropic_step1_input_cost_per_1m
            if is_step1
            else self._settings.anthropic_input_cost_per_1m
        )
        out_rate = (
            self._settings.anthropic_step1_output_cost_per_1m
            if is_step1
            else self._settings.anthropic_output_cost_per_1m
        )
        # Prompt caching: write = 1.25x input, read = 0.05x input (Anthropic 5.x rates)
        exact_cost = (
            (in_fresh * in_rate)
            + (cache_write * in_rate * 1.25)
            + (cache_read * in_rate * 0.05)
            + (out_tok * out_rate)
        ) / 1_000_000.0

        return VLMCallResult(
            raw_text=raw_text,
            prompt_tokens=total_in,
            completion_tokens=out_tok,
            latency_ms=total_elapsed_ms,
            model=str(body.get("model") or self.model_name),
            cost_override_usd=exact_cost,
        )
