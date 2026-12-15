from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import secrets

from .protocol import Frame, FrameType, MAX_PAYLOAD, ProtocolError


def make_frames(data: bytes, name: str, mime: str = "image/jpeg", transfer_id: int | None = None) -> list[Frame]:
    transfer_id = transfer_id or secrets.randbits(32) or 1
    manifest = json.dumps(
        {"name": Path(name).name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "mime": mime},
        separators=(",", ":"),
    ).encode()
    if len(manifest) > MAX_PAYLOAD:
        raise ProtocolError("manifesto excede um frame")
    chunks = [data[offset : offset + MAX_PAYLOAD] for offset in range(0, len(data), MAX_PAYLOAD)]
    total = len(chunks) + 2
    if total > 0xFFFF:
        raise ProtocolError("arquivo grande demais para LIP/1")
    frames = [Frame(FrameType.META, transfer_id, 0, total, manifest)]
    frames.extend(Frame(FrameType.DATA, transfer_id, index + 1, total, chunk) for index, chunk in enumerate(chunks))
    frames.append(Frame(FrameType.END, transfer_id, total - 1, total))
    return frames


@dataclass
class IncomingTransfer:
    transfer_id: int
    total: int
    manifest: dict[str, object] | None = None
    chunks: dict[int, bytes] = field(default_factory=dict)
    ended: bool = False

    def add(self, frame: Frame) -> None:
        if frame.transfer_id != self.transfer_id or frame.total != self.total:
            raise ProtocolError("frame pertence a outra transferência")
        if frame.type == FrameType.META:
            self.manifest = json.loads(frame.payload)
        elif frame.type == FrameType.DATA:
            self.chunks.setdefault(frame.sequence, frame.payload)
        elif frame.type == FrameType.END:
            self.ended = True

    def finish(self, output_dir: Path) -> Path:
        if not self.ended or self.manifest is None:
            raise ProtocolError("transferência incompleta")
        expected_data_frames = self.total - 2
        if set(self.chunks) != set(range(1, expected_data_frames + 1)):
            raise ProtocolError("faltam fragmentos")
        data = b"".join(self.chunks[index] for index in range(1, expected_data_frames + 1))
        if len(data) != self.manifest["size"] or hashlib.sha256(data).hexdigest() != self.manifest["sha256"]:
            raise ProtocolError("tamanho ou SHA-256 não confere")
        output_dir.mkdir(parents=True, exist_ok=True)
        destination = output_dir / Path(str(self.manifest["name"])).name
        if destination.exists():
            destination = destination.with_name(f"{destination.stem}-{self.transfer_id:08x}{destination.suffix}")
        temporary = destination.with_suffix(destination.suffix + ".part")
        temporary.write_bytes(data)
        temporary.replace(destination)
        return destination

