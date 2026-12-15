"""BLE transport for the same framed bytes used over USB."""

import asyncio
from queue import Empty, SimpleQueue
from threading import Thread

from bleak import BleakClient, BleakScanner
from serial import SerialException

from .protocol import MAX_PAYLOAD, MIN_FRAME_SIZE

SERVICE = "7ac30001-bdaf-4eef-a4cf-23eaab2c9150"
WRITE = "7ac30002-bdaf-4eef-a4cf-23eaab2c9150"
NOTIFY = "7ac30003-bdaf-4eef-a4cf-23eaab2c9150"
CHUNK_SIZE = 19
FINAL = 0x80


def chunks(data: bytes):
    for index, offset in enumerate(range(0, len(data), CHUNK_SIZE)):
        end = offset + CHUNK_SIZE
        yield bytes([index | (FINAL if end >= len(data) else 0)]) + data[offset:end]


class Reassembler:
    def __init__(self):
        self.data = bytearray()
        self.expected = 0

    def feed(self, chunk: bytes) -> bytes | None:
        if not 2 <= len(chunk) <= CHUNK_SIZE + 1:
            return None
        index = chunk[0] & ~FINAL
        if index == 0:
            self.expected = 0
            self.data.clear()
        if index != self.expected or len(self.data) + len(chunk) - 1 > MAX_PAYLOAD + MIN_FRAME_SIZE:
            return None
        self.data.extend(chunk[1:])
        self.expected += 1
        if chunk[0] & FINAL:
            return bytes(self.data)
        return None


class Bluetooth:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        Thread(target=self.loop.run_forever, daemon=True).start()

    def submit(self, coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, self.loop)

    async def scan(self):
        found = await BleakScanner.discover(timeout=5, service_uuids=[SERVICE], return_adv=True)
        return {
            f"{adv.local_name or device.name or 'Heltec'} ({device.address[-8:]})": device
            for device, adv in found.values()
        }

    async def connect(self, device):
        port = BluetoothPort(self, device)
        try:
            await port.client.connect()
            # Encrypted read triggers the OS passkey prompt on macOS.
            await asyncio.wait_for(port.client.read_gatt_char(NOTIFY), timeout=75)
            await port.client.start_notify(NOTIFY, port.receive)
        except Exception:
            await port.client.disconnect()
            raise
        return port


class BluetoothPort:
    def __init__(self, bluetooth, device):
        self.bluetooth = bluetooth
        self.incoming = SimpleQueue()
        self.assembler = Reassembler()
        self.client = BleakClient(
            device, services=[SERVICE], pair=True, timeout=90,
            disconnected_callback=lambda _: self.incoming.put(None),
        )
        self.last_write = None

    @property
    def in_waiting(self):
        return 0

    def receive(self, _characteristic, chunk):
        frame = self.assembler.feed(chunk)
        if frame is not None:
            self.incoming.put(frame)

    def read(self, _size):
        if self.last_write and self.last_write.done():
            try:
                self.last_write.result()
            except Exception as exc:
                raise SerialException(f"Falha na escrita BLE: {exc}") from exc
            finally:
                self.last_write = None
        try:
            data = self.incoming.get_nowait()
        except Empty:
            return b""
        if data is None:
            raise SerialException("A Heltec desconectou do Bluetooth")
        return data

    def write(self, data):
        previous = self.last_write

        async def send():
            if previous:
                await asyncio.wrap_future(previous)
            for chunk in chunks(data):
                await self.client.write_gatt_char(WRITE, chunk, response=True)

        self.last_write = self.bluetooth.submit(send())

    def close(self):
        if self.last_write:
            self.last_write.cancel()
        self.bluetooth.submit(self.client.disconnect())
