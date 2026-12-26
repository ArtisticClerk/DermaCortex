"""Memory-only image sanitization, EXIF stripping, resize, and lightweight quality metrics."""

from __future__ import annotations

import base64
import io
import math
from dataclasses import dataclass

from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError
from pillow_heif import register_heif_opener

from app.schemas import ImageStats

register_heif_opener()

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "HEIF", "HEIC"}
MAX_EDGE_PX = 1024
MIN_EDGE_PX = 160
MAX_DECODED_PIXELS = 25_000_000  # Guard against decompression bombs

# Heuristic telemetry thresholds (used directly by MockVLMAdapter; calibrate on Golden Test Set)
DARK_BRIGHTNESS_THRESHOLD = 42.0
OVEREXPOSED_BRIGHTNESS_THRESHOLD = 228.0
BLUR_SHARPNESS_THRESHOLD = 2.6
LOW_CONTRAST_STD_THRESHOLD = 8.0

Image.MAX_IMAGE_PIXELS = MAX_DECODED_PIXELS


class ImageValidationError(ValueError):
    """Raised when uploaded bytes cannot be safely decoded as a supported image."""


@dataclass(frozen=True, slots=True)
class PreparedImage:
    jpeg_bytes: bytes
    stats: ImageStats
    data_url: str


def _compute_sharpness_score(gray: Image.Image) -> float:
    """Compute a fast Laplacian-response standard deviation using Pillow only."""
    thumb = gray.copy()
    thumb.thumbnail((512, 512), Image.Resampling.BILINEAR)
    lap_kernel = ImageFilter.Kernel(
        size=(3, 3),
        kernel=(0, 1, 0, 1, -4, 1, 0, 1, 0),
        scale=1,
        offset=128,
    )
    edges = thumb.filter(lap_kernel)
    stat = ImageStat.Stat(edges)
    # Variance proxy centered at offset 128; smooth/blurry images stay near 0
    return round(float(stat.stddev[0]), 2)


def sanitize_and_prepare_image(raw_bytes: bytes, *, max_upload_bytes: int) -> PreparedImage:
    """Validate, EXIF-strip, resize (max 1024px), re-encode JPEG in memory, and measure stats."""
    if not raw_bytes:
        raise ImageValidationError("Uploaded image file is empty.")
    if len(raw_bytes) > max_upload_bytes:
        raise ImageValidationError(
            f"Image exceeds maximum allowed size ({max_upload_bytes // (1024 * 1024)} MB)."
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as opened:
            fmt = (opened.format or "").upper()
            if fmt not in ALLOWED_FORMATS:
                raise ImageValidationError(
                    f"Unsupported image format {fmt or 'unknown'!r}. Use JPEG, PNG, WebP, or HEIC."
                )
            if opened.width * opened.height > MAX_DECODED_PIXELS:
                raise ImageValidationError("Image pixel dimensions are too large.")

            # Apply orientation metadata safely, then discard all EXIF/ICC/XMP metadata
            transposed = ImageOps.exif_transpose(opened)
            rgb = transposed.convert("RGB")
            # Rebuild a fresh pixel buffer with zero metadata chunks
            clean = Image.new("RGB", rgb.size)
            clean.paste(rgb)
    except ImageValidationError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ImageValidationError("Could not decode image file safely.") from exc

    if min(clean.size) < MIN_EDGE_PX:
        raise ImageValidationError(
            f"Image resolution is too small ({clean.width}x{clean.height}). "
            f"Please provide at least {MIN_EDGE_PX}px on the shorter side."
        )

    if max(clean.size) > MAX_EDGE_PX:
        clean.thumbnail((MAX_EDGE_PX, MAX_EDGE_PX), Image.Resampling.LANCZOS)

    gray = clean.convert("L")
    luma_stat = ImageStat.Stat(gray)
    brightness_mean = round(float(luma_stat.mean[0]), 2)
    contrast_std = round(float(luma_stat.stddev[0]), 2)
    sharpness_score = _compute_sharpness_score(gray)

    if math.isnan(brightness_mean) or math.isnan(sharpness_score):
        raise ImageValidationError("Image pixel statistics are invalid.")

    out = io.BytesIO()
    clean.save(out, format="JPEG", quality=85, optimize=True)
    jpeg_bytes = out.getvalue()

    stats = ImageStats(
        width=clean.width,
        height=clean.height,
        brightness_mean=brightness_mean,
        contrast_std=contrast_std,
        sharpness_score=sharpness_score,
        exif_stripped=True,
        encoded_bytes=len(jpeg_bytes),
    )
    b64 = base64.b64encode(jpeg_bytes).decode("ascii")
    return PreparedImage(
        jpeg_bytes=jpeg_bytes,
        stats=stats,
        data_url=f"data:image/jpeg;base64,{b64}",
    )
