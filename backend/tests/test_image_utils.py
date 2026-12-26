"""Tests for memory-only image validation, EXIF stripping, resizing, and blur/brightness stats."""

from __future__ import annotations

import io

import pytest
from PIL import Image, ImageDraw, ImageFilter

from app.image_utils import ImageValidationError, sanitize_and_prepare_image


def _make_jpeg_with_exif(size: tuple[int, int] = (1600, 1200)) -> bytes:
    img = Image.new("RGB", size, (150, 108, 82))
    draw = ImageDraw.Draw(img)
    for x in range(0, size[0], 40):
        draw.line((x, 0, x, size[1]), fill=(110, 72, 54), width=3)
    exif = Image.Exif()
    exif[0x010F] = "TestCameraMaker"  # Make
    exif[0x0110] = "TestPhoneModel"   # Model
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92, exif=exif.tobytes())
    return buf.getvalue()


def test_strips_exif_and_resizes_to_max_1024() -> None:
    raw = _make_jpeg_with_exif((1600, 1200))
    prepared = sanitize_and_prepare_image(raw, max_upload_bytes=3 * 1024 * 1024)
    assert prepared.stats.exif_stripped is True
    assert max(prepared.stats.width, prepared.stats.height) == 1024
    assert prepared.data_url.startswith("data:image/jpeg;base64,")

    with Image.open(io.BytesIO(prepared.jpeg_bytes)) as reopened:
        assert len(reopened.getexif()) == 0
        assert reopened.format == "JPEG"


def test_blurry_image_scores_lower_sharpness_than_crisp() -> None:
    crisp = Image.new("RGB", (600, 600), (140, 100, 78))
    draw = ImageDraw.Draw(crisp)
    for y in range(20, 580, 24):
        for x in range(20, 580, 24):
            draw.rectangle((x, y, x + 10, y + 10), fill=(70, 44, 34))
    blurry = crisp.filter(ImageFilter.GaussianBlur(radius=10))

    c_buf, b_buf = io.BytesIO(), io.BytesIO()
    crisp.save(c_buf, format="JPEG")
    blurry.save(b_buf, format="JPEG")

    c_prep = sanitize_and_prepare_image(c_buf.getvalue(), max_upload_bytes=3 * 1024 * 1024)
    b_prep = sanitize_and_prepare_image(b_buf.getvalue(), max_upload_bytes=3 * 1024 * 1024)
    assert c_prep.stats.sharpness_score > b_prep.stats.sharpness_score


def test_rejects_non_image_bytes_and_tiny_images() -> None:
    with pytest.raises(ImageValidationError):
        sanitize_and_prepare_image(b"not an image at all", max_upload_bytes=1024 * 1024)

    tiny = Image.new("RGB", (64, 64), (120, 90, 70))
    buf = io.BytesIO()
    tiny.save(buf, format="PNG")
    with pytest.raises(ImageValidationError, match="too small"):
        sanitize_and_prepare_image(buf.getvalue(), max_upload_bytes=1024 * 1024)


def test_accepts_heif_and_converts_to_exif_stripped_jpeg() -> None:
    import pillow_heif

    pillow_heif.register_heif_opener()
    img = Image.new("RGB", (400, 300), (165, 120, 95))
    ImageDraw.Draw(img).rectangle([80, 60, 300, 220], fill=(110, 70, 52))
    buf = io.BytesIO()
    img.save(buf, format="HEIF", quality=85)

    prepared = sanitize_and_prepare_image(buf.getvalue(), max_upload_bytes=3 * 1024 * 1024)
    assert prepared.stats.exif_stripped is True
    assert prepared.stats.width == 400
    assert prepared.stats.height == 300
    with Image.open(io.BytesIO(prepared.jpeg_bytes)) as reopened:
        assert reopened.format == "JPEG"
        assert len(reopened.getexif()) == 0
