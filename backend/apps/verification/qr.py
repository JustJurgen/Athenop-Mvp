"""Read a QR code from a photo (a screenshot, a picture of the patient's phone)."""

from __future__ import annotations

import io

import zxingcpp
from PIL import Image, UnidentifiedImageError

MAX_PIXELS = 40_000_000  # refuse enormous pictures before decoding: this is a public-facing endpoint


def decode_qr_from_image(data: bytes) -> list[str]:
    """The texts of the QR codes in the image, in reading order. Nothing is written to disk."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ValueError("image too large")
            image = image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("not a readable image") from exc
    results = zxingcpp.read_barcodes(image, formats=zxingcpp.BarcodeFormat.QRCode)
    return [r.text for r in results if r.text and len(r.text) <= 200]
