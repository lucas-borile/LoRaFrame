from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps


def prepare_image(path: Path, max_size: tuple[int, int] = (640, 480), quality: int = 70) -> bytes:
    """Corrige orientação, reduz e converte uma imagem para JPEG."""
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        image.thumbnail(max_size, Image.Resampling.LANCZOS)
        if image.mode not in ("RGB", "L"):
            background = Image.new("RGB", image.size, "white")
            if "A" in image.getbands():
                background.paste(image, mask=image.getchannel("A"))
            else:
                background.paste(image.convert("RGB"))
            image = background
        output = BytesIO()
        image.convert("RGB").save(output, "JPEG", quality=quality, optimize=True)
        return output.getvalue()

