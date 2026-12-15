from __future__ import annotations

from collections.abc import Iterator
import time

import serial
from serial.tools import list_ports

from .protocol import Frame, FrameType, StreamDecoder


def available_ports() -> list[tuple[str, str]]:
    return [(item.device, item.description) for item in list_ports.comports()]


class SerialLink:
    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 0.2) -> None:
        self.serial = serial.Serial(port, baudrate, timeout=timeout, write_timeout=5)
        self.decoder = StreamDecoder()
        time.sleep(1.5)  # placas podem reiniciar ao abrir a serial
        self.serial.reset_input_buffer()

    def close(self) -> None:
        self.serial.close()

    def __enter__(self) -> "SerialLink":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def send(self, frame: Frame) -> None:
        self.serial.write(frame.encode())
        self.serial.flush()

    def frames(self) -> Iterator[Frame]:
        while True:
            yield from self.decoder.feed(self.serial.read(self.serial.in_waiting or 1))

    def wait_for_ack(self, frame: Frame, timeout: float = 15.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            incoming_frames = self.decoder.feed(self.serial.read(self.serial.in_waiting or 1))
            for incoming in incoming_frames:
                if incoming.type == FrameType.ERROR and incoming.transfer_id == frame.transfer_id:
                    raise OSError(incoming.payload.decode(errors="replace"))
                if incoming.type == FrameType.ACK and incoming.transfer_id == frame.transfer_id and incoming.sequence == frame.sequence:
                    return
        raise TimeoutError(f"sem confirmação para bloco {frame.sequence}")

