"""Optional OpenBSP (open-bsp-api / Supabase) WhatsApp webhook adapter.

Designed for DPDP-aligned zero retention:
- Inbound skin photos are downloaded bounded in memory, immediately EXIF-stripped via
  sanitize_and_prepare_image(), held only briefly in RAM during optional button taps,
  and discarded right after inference (or on TTL expiry / opt-out).
- Uses OpenBSP's standard header pair: `apikey` (Supabase anon key) + `api-key` (org key).
- Keeps all webhook flows behind OPENBSP_ENABLED=true + timing-safe OPENBSP_WEBHOOK_SECRET.
"""

from __future__ import annotations

import hmac
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.image_utils import ImageValidationError, PreparedImage, sanitize_and_prepare_image
from app.schemas import SkinTriageResult, SymptomChip, UserContext

logger = logging.getLogger("dermacortex.openbsp")

# Quick-reply button IDs (strictly <= 3 buttons per Meta WhatsApp interactive message)
BTN_CONSENT_YES = "dc_consent_yes"
BTN_CONSENT_NO = "dc_consent_no"
BTN_ANALYZE_NOW = "dc_analyze_now"
BTN_SYM_ITCHY_DRY = "dc_sym_itchy_dry"
BTN_SYM_URGENT = "dc_sym_urgent"

_ALLOWED_LOCAL_HTTP_HOSTS = frozenset({"localhost", "127.0.0.1", "host.docker.internal"})

SessionStage = Literal["awaiting_consent", "awaiting_photo", "awaiting_context"]

URGENCY_HEADLINE: dict[str, str] = {
    "urgent_medical_care": "URGENT — Seek immediate in-person medical care",
    "prompt_dermatologist": "Prompt dermatologist review recommended",
    "routine_dermatologist": "Consider a routine dermatologist visit",
    "self_care_observation": "Low-urgency visual pattern — continue monitoring",
}


class OpenBSPMessageRecord(BaseModel):
    """Flexible normalized inbound message record matching OpenBSP / Supabase messages rows."""

    model_config = ConfigDict(extra="ignore")

    id: str = ""
    organization_id: str = ""
    organization_address: str = ""
    conversation_address: str = ""
    contact_id: str = ""
    conversation_id: str = ""
    direction: Literal["inbound", "outbound", "incoming", "outgoing"] | str = "inbound"
    message_type: str = Field(default="text", alias="type")
    text: str = ""
    button_id: str = ""
    media_url: str = ""
    media_mime_type: str = ""
    # Optional nested Supabase/Meta-like content dict for flexible trigger payloads
    content: dict[str, Any] = Field(default_factory=dict)


class OpenBSPWebhookPayload(BaseModel):
    """Accepts OpenBSP (`{id, entity, action, data}`), Supabase trigger (`{type, table, record}`), or flat row."""

    model_config = ConfigDict(extra="ignore")

    # OpenBSP webhook envelope (INTEGRATING.md)
    id: str = ""
    entity: str = ""
    action: str = ""
    data: OpenBSPMessageRecord | None = None
    # Raw Supabase DB trigger envelope
    event_type: str = Field(default="INSERT", alias="type")
    table: str = "messages"
    record: OpenBSPMessageRecord | None = None
    # Flat fallback fields if caller sends message object directly
    organization_id: str = ""
    organization_address: str = ""
    conversation_address: str = ""
    contact_id: str = ""
    conversation_id: str = ""
    direction: str = "inbound"
    text: str = ""
    button_id: str = ""
    media_url: str = ""
    media_mime_type: str = ""
    content: dict[str, Any] = Field(default_factory=dict)

    def extract_message(self) -> OpenBSPMessageRecord:
        if self.data is not None:
            return self.data
        if self.record is not None:
            return self.record
        return OpenBSPMessageRecord(
            id=self.id,
            organization_id=self.organization_id,
            organization_address=self.organization_address,
            conversation_address=self.conversation_address,
            contact_id=self.contact_id,
            conversation_id=self.conversation_id,
            direction=self.direction,
            type="image" if self.media_url else "text",
            text=self.text,
            button_id=self.button_id,
            media_url=self.media_url,
            media_mime_type=self.media_mime_type,
            content=self.content,
        )


def extract_bearer_or_secret(authorization_header: str, x_openbsp_secret: str) -> str:
    """Prefer OpenBSP's `Authorization: Bearer <token>`, fallback to `X-OpenBSP-Secret`."""
    auth = authorization_header.strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return x_openbsp_secret.strip()


def verify_webhook_secret(provided: str, expected: str) -> bool:
    """Timing-safe webhook secret validation. Fails closed when expected secret is empty."""
    clean_expected = expected.strip()
    if not clean_expected:
        return False
    return hmac.compare_digest(
        provided.strip().encode("utf-8"),
        clean_expected.encode("utf-8"),
    )


def _is_safe_media_url(url: str) -> bool:
    """Allow HTTPS URLs, or HTTP strictly for local/Docker development hosts."""
    parsed = urlparse(url.strip())
    if parsed.scheme == "https" and bool(parsed.netloc):
        return True
    if parsed.scheme == "http" and (parsed.hostname or "").lower() in _ALLOWED_LOCAL_HTTP_HOSTS:
        return True
    return False


def _extract_normalized_inputs(msg: OpenBSPMessageRecord) -> tuple[str, str, str]:
    """Return `(text, button_id, media_url)` tolerating nested OpenBSP `content` dicts."""
    text = msg.text.strip()
    button_id = msg.button_id.strip()
    media_url = msg.media_url.strip()

    content = msg.content or {}
    if not text and isinstance(content.get("text"), str):
        text = content["text"].strip()
    if not text and isinstance(content.get("body"), str):
        text = content["body"].strip()

    if not button_id:
        interactive = content.get("interactive")
        if isinstance(interactive, dict):
            btn_reply = interactive.get("button_reply")
            if isinstance(btn_reply, dict) and isinstance(btn_reply.get("id"), str):
                button_id = btn_reply["id"].strip()
        elif isinstance(content.get("button_id"), str):
            button_id = content["button_id"].strip()

    if not media_url:
        image_obj = content.get("image")
        if isinstance(image_obj, dict) and isinstance(image_obj.get("url"), str):
            media_url = image_obj["url"].strip()
        elif isinstance(content.get("media_url"), str):
            media_url = content["media_url"].strip()
        elif isinstance(content.get("url"), str) and msg.message_type.lower() in {
            "image",
            "document",
        }:
            media_url = content["url"].strip()

    return text, button_id, media_url


def _format_button_reply(
    *,
    body: str,
    buttons: list[tuple[str, str]],
) -> dict[str, Any]:
    """Build Meta/OpenBSP interactive quick-reply payload (max 3 buttons)."""
    return {
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": btn_id, "title": title[:20]}}
                    for btn_id, title in buttons[:3]
                ]
            },
        },
    }


def format_whatsapp_triage_reply(result: SkinTriageResult) -> tuple[str, bool]:
    """Format a SkinTriageResult cleanly for WhatsApp text + return `handoff_recommended`."""
    urgency = result.urgency_level
    handoff = urgency in {"prompt_dermatologist", "urgent_medical_care"}
    lines: list[str] = [
        f"*{URGENCY_HEADLINE.get(urgency, urgency)}*",
    ]

    if urgency == "urgent_medical_care":
        lines.append(
            "Emergency: In India call *112 / 108* immediately for breathing trouble, "
            "lip/throat swelling, high fever, or severe rapidly spreading pain."
        )

    if result.image_quality.status in {"rejected", "retake_recommended"}:
        q_label = (
            "Photo quality too low to assess reliably."
            if result.image_quality.status == "rejected"
            else "Tip: A brighter, sharper natural-light photo may improve observations."
        )
        lines.append(f"\n_{q_label}_")

    if result.red_flags_detected:
        lines.append("\n*Warning Signs Flagged:*")
        for flag in result.red_flags_detected[:3]:
            lines.append(f"• {flag.label}")

    if result.possible_conditions:
        heading = (
            "*Closest Visual Match* _(not a diagnosis)_:"
            if len(result.possible_conditions) == 1
            else "*Close Visual Matches* _(not a diagnosis)_:"
        )
        lines.append(f"\n{heading}")
        show_numbers = len(result.possible_conditions) > 1
        for idx, cond in enumerate(result.possible_conditions[:3], start=1):
            prefix = f"{idx}. " if show_numbers else "• "
            score = (
                f" ({round(cond.confidence_score * 100)}% relative match)"
                if isinstance(cond.confidence_score, float) and cond.confidence_score > 0
                else ""
            )
            lines.append(f"{prefix}{cond.display_label}{score}")

    if result.questions_for_doctor:
        lines.append("\n*Questions for Your Dermatologist:*")
        for q in result.questions_for_doctor[:3]:
            lines.append(f"• {q}")

    if handoff:
        lines.append(
            "\nA clinic clinician can review this chat directly if you'd like follow-up."
        )

    lines.append(
        "\n_Non-diagnostic visual observations only — not a medical diagnosis or prescription._"
    )
    return "\n".join(lines), handoff


@dataclass(slots=True)
class OpenBSPSession:
    stage: SessionStage = "awaiting_consent"
    consent_accepted: bool = False
    prepared_image: PreparedImage | None = None
    symptoms: list[SymptomChip] = field(default_factory=list)
    updated_at: float = field(default_factory=time.monotonic)


class OpenBSPSessionStore:
    """TTL-backed in-memory session store (swap for Redis/Supabase when scaling replicas)."""

    def __init__(self, ttl_seconds: int = 1800) -> None:
        self._ttl_seconds = max(60, ttl_seconds)
        self._sessions: dict[str, OpenBSPSession] = {}

    def _evict_expired(self, now: float) -> None:
        expired = [k for k, v in self._sessions.items() if (now - v.updated_at) > self._ttl_seconds]
        for key in expired:
            session = self._sessions.pop(key, None)
            if session is not None:
                session.prepared_image = None

    def get(self, key: str) -> OpenBSPSession:
        now = time.monotonic()
        self._evict_expired(now)
        existing = self._sessions.get(key)
        if existing is None:
            existing = OpenBSPSession()
            self._sessions[key] = existing
        existing.updated_at = now
        return existing

    def clear(self, key: str) -> None:
        session = self._sessions.pop(key, None)
        if session is not None:
            session.prepared_image = None

    def active_count(self) -> int:
        self._evict_expired(time.monotonic())
        return len(self._sessions)


class OutboundMessenger(Protocol):
    async def send_message(
        self,
        *,
        organization_id: str,
        conversation_id: str,
        contact_id: str,
        payload: dict[str, Any],
        organization_address: str = "",
        conversation_address: str = "",
        handoff_recommended: bool = False,
    ) -> None: ...

    async def download_media(self, url: str, *, max_bytes: int) -> bytes: ...


class OpenBSPHttpClient:
    """Thin async REST client for OpenBSP (Supabase PostgREST) using apikey + api-key headers."""

    def __init__(
        self,
        *,
        base_url: str,
        supabase_anon_key: str,
        api_key: str,
        timeout_seconds: float = 15.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._supabase_anon_key = supabase_anon_key
        self._api_key = api_key
        self._timeout = timeout_seconds

    def _auth_headers(self) -> dict[str, str]:
        return {
            "apikey": self._supabase_anon_key,
            "api-key": self._api_key,
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        }

    async def send_message(
        self,
        *,
        organization_id: str,
        conversation_id: str,
        contact_id: str,
        payload: dict[str, Any],
        organization_address: str = "",
        conversation_address: str = "",
        handoff_recommended: bool = False,
    ) -> None:
        endpoint = f"{self._base_url}/rest/v1/messages"
        row: dict[str, Any] = {
            "direction": "outgoing",
            "content": payload,
        }
        if organization_address:
            row["organization_address"] = organization_address
        if conversation_address:
            row["conversation_address"] = conversation_address
        if organization_id:
            row["organization_id"] = organization_id
        if conversation_id:
            row["conversation_id"] = conversation_id
        if contact_id:
            row["contact_id"] = contact_id
        if handoff_recommended:
            row["metadata"] = {"source": "dermacortex", "handoff_recommended": True}
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(endpoint, headers=self._auth_headers(), json=row)
            if resp.status_code >= 400:
                logger.error(
                    "openbsp_send_failed status=%d conversation_id=%s",
                    resp.status_code,
                    conversation_id or conversation_address,
                )
                resp.raise_for_status()

    async def download_media(self, url: str, *, max_bytes: int) -> bytes:
        if not _is_safe_media_url(url):
            raise ImageValidationError("Rejected unsafe media URL scheme.")
        async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=False) as client:
            async with client.stream(
                "GET",
                url,
                headers={
                    "apikey": self._supabase_anon_key,
                    "api-key": self._api_key,
                },
            ) as resp:
                resp.raise_for_status()
                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes(chunk_size=64 * 1024):
                    total += len(chunk)
                    if total > max_bytes:
                        raise ImageValidationError(
                            f"Media exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB)."
                        )
                    chunks.append(chunk)
                return b"".join(chunks)


async def handle_openbsp_event(
    *,
    event: OpenBSPWebhookPayload,
    sessions: OpenBSPSessionStore,
    messenger: OutboundMessenger,
    run_triage: Any,
    max_upload_bytes: int,
    consume_daily_quota: Any,
) -> dict[str, Any]:
    """Process one inbound OpenBSP webhook event cleanly without retaining raw image bytes."""
    msg = event.extract_message()
    if str(msg.direction).lower() not in {"inbound", "incoming"}:
        return {"status": "ignored", "reason": "non_inbound"}

    session_key = msg.conversation_id or msg.conversation_address or msg.contact_id
    if not session_key:
        return {"status": "ignored", "reason": "missing_conversation_or_contact_id"}

    text, button_id, media_url = _extract_normalized_inputs(msg)
    session = sessions.get(session_key)

    async def reply(payload: dict[str, Any], *, handoff: bool = False) -> None:
        await messenger.send_message(
            organization_id=msg.organization_id,
            conversation_id=msg.conversation_id,
            contact_id=msg.contact_id,
            organization_address=msg.organization_address,
            conversation_address=msg.conversation_address,
            payload=payload,
            handoff_recommended=handoff,
        )

    # Global reset / opt-out keywords
    if button_id == BTN_CONSENT_NO or text.lower() in {"stop", "cancel", "decline"}:
        sessions.clear(session_key)
        await reply(
            {
                "type": "text",
                "text": {
                    "body": (
                        "Understood — no image was stored or analyzed. "
                        "Reply anytime to start again."
                    )
                },
            }
        )
        return {"status": "ok", "action": "cleared_opt_out"}

    if not session.consent_accepted:
        if button_id == BTN_CONSENT_YES or text.lower() in {"i consent", "consent", "yes", "agree"}:
            session.consent_accepted = True
            session.stage = "awaiting_photo"
            await reply(
                {
                    "type": "text",
                    "text": {
                        "body": (
                            "Thanks. Please send *1 clear, natural-light photo* centered on the "
                            "skin area (tip: flash off; send as a Document if blurry)."
                        )
                    },
                }
            )
            return {"status": "ok", "action": "consent_accepted"}

        await reply(
            _format_button_reply(
                body=(
                    "Welcome to *DermaCortex*.\n"
                    "Not a medical diagnosis or prescription. Photos are stripped of EXIF/location "
                    "data, analyzed in memory, and discarded immediately.\n\n"
                    "Do you consent to proceed?"
                ),
                buttons=[
                    (BTN_CONSENT_YES, "I Consent"),
                    (BTN_CONSENT_NO, "Decline"),
                ],
            )
        )
        return {"status": "ok", "action": "requested_consent"}

    # Handle photo upload (works both in awaiting_photo and to replace an earlier photo)
    if media_url:
        try:
            raw_bytes = await messenger.download_media(media_url, max_bytes=max_upload_bytes)
            prepared = sanitize_and_prepare_image(raw_bytes, max_upload_bytes=max_upload_bytes)
            del raw_bytes
        except ImageValidationError as exc:
            await reply(
                {
                    "type": "text",
                    "text": {"body": f"Could not use that photo: {exc}\nPlease send another JPEG/PNG/WebP/HEIC photo."},
                }
            )
            return {"status": "ok", "action": "invalid_image"}

        session.prepared_image = prepared
        session.stage = "awaiting_context"
        await reply(
            _format_button_reply(
                body=(
                    "Photo received (EXIF stripped).\n"
                    "Tap *Analyze now* or add a quick symptom clue:"
                ),
                buttons=[
                    (BTN_ANALYZE_NOW, "Analyze now"),
                    (BTN_SYM_ITCHY_DRY, "Itchy / Dry"),
                    (BTN_SYM_URGENT, "Bleeding / Fever"),
                ],
            )
        )
        return {"status": "ok", "action": "photo_staged"}

    # Handle analysis trigger buttons
    if session.prepared_image is not None and button_id in {
        BTN_ANALYZE_NOW,
        BTN_SYM_ITCHY_DRY,
        BTN_SYM_URGENT,
    }:
        if not consume_daily_quota():
            sessions.clear(session_key)
            await reply(
                {
                    "type": "text",
                    "text": {
                        "body": "Daily scan limit reached. Please try again tomorrow or contact the clinic directly."
                    },
                },
                handoff=True,
            )
            return {"status": "ok", "action": "daily_quota_reached"}

        symptoms: list[SymptomChip] = []
        if button_id == BTN_SYM_ITCHY_DRY:
            symptoms = ["itchy", "dry_or_flaky"]
        elif button_id == BTN_SYM_URGENT:
            symptoms = ["bleeding", "fever_or_unwell"]

        prepared = session.prepared_image
        # Drop photo bytes from session BEFORE calling VLM so nothing lingers on error
        sessions.clear(session_key)
        ctx = UserContext(
            symptoms=symptoms,
            consent_accepted=True,
            consent_version="2026-12-v2",
        )
        result: SkinTriageResult = await run_triage(prepared, ctx)
        formatted, handoff = format_whatsapp_triage_reply(result)
        await reply({"type": "text", "text": {"body": formatted}}, handoff=handoff)
        return {
            "status": "ok",
            "action": "triage_sent",
            "urgency_level": result.urgency_level,
            "handoff_recommended": handoff,
        }

    # Friendly fallback nudge
    if session.stage == "awaiting_context" and session.prepared_image is not None:
        await reply(
            _format_button_reply(
                body="Tap one of the buttons below to run your visual observation:",
                buttons=[
                    (BTN_ANALYZE_NOW, "Analyze now"),
                    (BTN_SYM_ITCHY_DRY, "Itchy / Dry"),
                    (BTN_SYM_URGENT, "Bleeding / Fever"),
                ],
            )
        )
        return {"status": "ok", "action": "reprompt_context"}

    await reply(
        {
            "type": "text",
            "text": {"body": "Please send *1 clear, natural-light photo* of the skin area to begin."},
        }
    )
    return {"status": "ok", "action": "reprompt_photo"}
