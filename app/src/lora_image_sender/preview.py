"""Independent JPEG strips, preceded by a low-resolution preview."""

from io import BytesIO
from pathlib import Path
from struct import Struct

from PIL import Image, ImageOps

from .protocol import ProtocolError

SIZE = Struct("<HH")
LENGTH = Struct("<H")
STRIP_HEIGHT = 48


def pack_image(path: Path) -> bytes:
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    image.thumbnail((480, 360), Image.Resampling.LANCZOS)
    thumbnail = image.copy()
    thumbnail.thumbnail((96, 72), Image.Resampling.LANCZOS)
    parts = [SIZE.pack(*image.size)]
    for tile in [thumbnail] + [
        image.crop((0, top, image.width, min(top + STRIP_HEIGHT, image.height)))
        for top in range(0, image.height, STRIP_HEIGHT)
    ]:
        buffer = BytesIO()
        tile.save(buffer, "JPEG", quality=65, optimize=True)
        payload = buffer.getvalue()
        parts.extend((LENGTH.pack(len(payload)), payload))
    return b"".join(parts)


class Preview:
    def __init__(self) -> None:
        self.buffer = bytearray()
        self.size = None
        self.image = None
        self.top = 0

    def feed(self, data: bytes) -> bool:
        self.buffer.extend(data)
        if self.size is None:
            if len(self.buffer) < SIZE.size:
                return False
            width, height = SIZE.unpack_from(self.buffer)
            del self.buffer[:SIZE.size]
            if not (1 <= width <= 480 and 1 <= height <= 360):
                raise ProtocolError("Dimensões da prévia inválidas")
            self.size = width, height
        changed = False
        while len(self.buffer) >= LENGTH.size:
            length, = LENGTH.unpack_from(self.buffer)
            end = LENGTH.size + length
            if len(self.buffer) < end:
                break
            with Image.open(BytesIO(self.buffer[LENGTH.size:end]), formats=["JPEG"]) as tile:
                width, height = self.size
                if self.image is None:
                    if tile.width > 96 or tile.height > 72:
                        raise ProtocolError("Miniatura inválida")
                    self.image = tile.convert("RGB").resize(self.size, Image.Resampling.BILINEAR)
                else:
                    expected = min(STRIP_HEIGHT, height - self.top)
                    if tile.size != (width, expected):
                        raise ProtocolError("Faixa de imagem inválida")
                    self.image.paste(tile.convert("RGB"), (0, self.top))
                    self.top += expected
            del self.buffer[:end]
            changed = True
        return changed

    @property
    def complete(self) -> bool:
        return self.size is not None and self.top == self.size[1] and not self.buffer
