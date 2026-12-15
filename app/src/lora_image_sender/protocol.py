"""Codec compartilhado conceitualmente com o firmware para o protocolo LIP/1."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
import struct
import zlib

MAGIC = b"LI"
VERSION = 1
MAX_PAYLOAD = 192
HEADER = struct.Struct("<2sBBIHHB")
CRC = struct.Struct("<I")
MIN_FRAME_SIZE = HEADER.size + CRC.size


class FrameType(IntEnum):
    META = 1
    DATA = 2
    END = 3
    ACK = 4
    ERROR = 5
    READY = 6
    HELLO = 7
    OFFER = 8
    ACCEPT = 9
    DECLINE = 10
    SAVED = 11


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Frame:
    type: FrameType
    transfer_id: int
    sequence: int
    total: int
    payload: bytes = b""

    def encode(self) -> bytes:
        if len(self.payload) > MAX_PAYLOAD:
            raise ProtocolError(f"payload excede {MAX_PAYLOAD} bytes")
        if not 0 <= self.transfer_id <= 0xFFFFFFFF:
            raise ProtocolError("transfer_id fora da faixa")
        if not 0 <= self.sequence <= 0xFFFF or not 0 <= self.total <= 0xFFFF:
            raise ProtocolError("sequence/total fora da faixa")
        header = HEADER.pack(
            MAGIC,
            VERSION,
            int(self.type),
            self.transfer_id,
            self.sequence,
            self.total,
            len(self.payload),
        )
        checksum = zlib.crc32(header[2:] + self.payload) & 0xFFFFFFFF
        return header + self.payload + CRC.pack(checksum)

    @classmethod
    def decode(cls, raw: bytes) -> "Frame":
        if len(raw) < MIN_FRAME_SIZE:
            raise ProtocolError("frame incompleto")
        magic, version, kind, transfer_id, sequence, total, length = HEADER.unpack_from(raw)
        expected_length = HEADER.size + length + CRC.size
        if magic != MAGIC or version != VERSION:
            raise ProtocolError("magic ou versão inválida")
        if len(raw) != expected_length:
            raise ProtocolError("tamanho inválido")
        expected_crc = CRC.unpack_from(raw, HEADER.size + length)[0]
        actual_crc = zlib.crc32(raw[2 : HEADER.size + length]) & 0xFFFFFFFF
        if expected_crc != actual_crc:
            raise ProtocolError("CRC inválido")
        try:
            frame_type = FrameType(kind)
        except ValueError as exc:
            raise ProtocolError(f"tipo desconhecido: {kind}") from exc
        return cls(frame_type, transfer_id, sequence, total, raw[HEADER.size:-CRC.size])


class StreamDecoder:
    """Extrai frames de um fluxo serial e se recupera de bytes espúrios."""

    def __init__(self) -> None:
        self.buffer = bytearray()

    def feed(self, data: bytes) -> list[Frame]:
        self.buffer.extend(data)
        frames: list[Frame] = []
        while True:
            start = self.buffer.find(MAGIC)
            if start < 0:
                self.buffer[:] = self.buffer[-1:] if self.buffer.endswith(MAGIC[:1]) else b""
                break
            if start:
                del self.buffer[:start]
            if len(self.buffer) < HEADER.size:
                break
            payload_length = self.buffer[HEADER.size - 1]
            frame_length = HEADER.size + payload_length + CRC.size
            if len(self.buffer) < frame_length:
                break
            candidate = bytes(self.buffer[:frame_length])
            try:
                frames.append(Frame.decode(candidate))
                del self.buffer[:frame_length]
            except ProtocolError:
                del self.buffer[0]
        return frames

