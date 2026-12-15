"""Desktop interface for discovery, consent and progressive image reception."""

from collections import deque
import hashlib
import json
from pathlib import Path
import random
import time
import tkinter as tk
from tkinter import filedialog, ttk

from PIL import ImageTk
import serial

from .ble_link import Bluetooth
from .preview import Preview, pack_image
from .protocol import Frame, FrameType as Kind, ProtocolError, StreamDecoder
from .serial_link import available_ports
from .transfer import make_frames


class Desktop:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("LoRa Image Sender")
        self.root.minsize(550, 450)
        self.identity = 0
        self.port = None
        self.bluetooth = None
        self.ble_devices = {}
        self.connection_task = None
        self.scan_task = None
        self.identity_deadline = 0
        self.identity_retry = 0
        self.decoder = StreamDecoder()
        self.peers = {}
        self.labels = {}
        self.queue = deque()
        self.pending = None
        self.session = None
        self.preview = None
        self.photo = None
        self.next_hello = 0
        self.status = tk.StringVar(value="Conecte uma Heltec por USB ou Bluetooth LE.")
        self.name = tk.StringVar(value="—")

        body = ttk.Frame(root, padding=16)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(5, weight=1)
        ttk.Label(body, text="Seu nome").grid(row=0, column=0, sticky="w")
        ttk.Label(body, textvariable=self.name).grid(row=0, column=1, sticky="w", pady=3)
        self.transport = ttk.Combobox(body, state="readonly", values=("USB", "Bluetooth LE"), width=13)
        self.transport.current(0)
        self.transport.grid(row=1, column=0, sticky="w", padx=(0, 7))
        self.transport.bind("<<ComboboxSelected>>", lambda _: self.refresh_ports())
        self.ports = ttk.Combobox(body, state="readonly")
        self.ports.grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Button(body, text="Atualizar", command=self.refresh_ports).grid(row=1, column=2)
        self.connect_button = ttk.Button(body, text="Conectar", command=self.connect)
        self.connect_button.grid(row=2, column=1, sticky="w", pady=3)
        ttk.Label(body, text="Destinatário").grid(row=3, column=0, sticky="w")
        self.recipient = ttk.Combobox(body, state="readonly")
        self.recipient.grid(row=3, column=1, sticky="ew", pady=3)
        ttk.Button(body, text="Escolher imagem…", command=self.choose).grid(row=3, column=2)
        actions = ttk.Frame(body)
        actions.grid(row=4, column=0, columnspan=3, sticky="ew", pady=8)
        ttk.Label(actions, textvariable=self.status, wraplength=510).pack(anchor="w")
        self.accept = ttk.Button(actions, text="Aceitar", command=lambda: self.reply(True))
        self.decline = ttk.Button(actions, text="Recusar", command=lambda: self.reply(False))
        self.view = ttk.Label(body, anchor="center")
        self.view.grid(row=5, column=0, columnspan=3, sticky="nsew")
        self.refresh_ports()
        self.root.after(30, self.tick)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def close(self) -> None:
        if self.port:
            self.port.close()
        self.root.destroy()

    def refresh_ports(self) -> None:
        if self.transport.get() == "Bluetooth LE":
            if self.scan_task is None and not self.port and self.connection_task is None:
                if self.bluetooth is None:
                    self.bluetooth = Bluetooth()
                self.ports.set("")
                self.ports.configure(values=())
                self.scan_task = self.bluetooth.submit(self.bluetooth.scan())
                self.status.set("Procurando Heltecs por Bluetooth…")
            return
        values = [port for port, _ in available_ports()]
        self.ports.configure(values=values)
        if values and self.ports.get() not in values:
            self.ports.current(next((i for i, p in enumerate(values) if "usbserial" in p), 0))

    def connect(self) -> None:
        if self.port:
            self.port.close()
            self.port = None
            self.identity = 0
            self.name.set("—")
            self.peers.clear()
            self.update_peers()
            self.reset("Desconectado.")
            self.connect_button.configure(text="Conectar")
            self.transport.configure(state="readonly")
            return
        if self.connection_task is not None:
            return
        if not self.ports.get():
            self.status.set("Selecione uma Heltec.")
            return
        if self.transport.get() == "Bluetooth LE":
            device = self.ble_devices.get(self.ports.get())
            if device is not None:
                self.connection_task = self.bluetooth.submit(self.bluetooth.connect(device))
                self.transport.configure(state="disabled")
                self.status.set("Conectando por Bluetooth… Se o sistema pedir um código, confira o OLED da Heltec.")
            return
        try:
            port = serial.Serial(self.ports.get(), 115200, timeout=0, write_timeout=1)
        except OSError as exc:
            self.status.set(str(exc))
            return
        self.connected(port)

    def connected(self, port) -> None:
        self.port = port
        self.decoder = StreamDecoder()
        self.identity_retry = time.monotonic()
        self.identity_deadline = self.identity_retry + 12
        self.connect_button.configure(text="Desconectar")
        self.transport.configure(state="disabled")
        self.status.set("Lendo nome da Heltec…")

    def reset(self, message: str) -> None:
        self.session = None
        self.pending = None
        self.queue.clear()
        self.accept.pack_forget()
        self.decline.pack_forget()
        self.status.set(message)

    def update_peers(self) -> None:
        self.labels = {f"{name} ({peer:08x})": peer for peer, (name, _) in self.peers.items()}
        self.recipient.configure(values=list(self.labels))
        if self.recipient.get() not in self.labels:
            self.recipient.set(next(iter(self.labels), ""))

    def control(self, kind: Kind, **fields: object) -> None:
        session = self.session
        payload = json.dumps({"from": self.identity, "to": session["peer"], **fields},
                             ensure_ascii=False, separators=(",", ":")).encode()
        self.queue.append(Frame(kind, session["id"], 0, 0, payload))

    def choose(self) -> None:
        peer = self.labels.get(self.recipient.get())
        if self.session or not self.port:
            return
        if peer is None:
            self.status.set("Aguarde a descoberta e selecione um destinatário.")
            return
        filename = filedialog.askopenfilename(filetypes=[
            ("Imagens", "*.png *.jpg *.jpeg *.webp *.bmp"), ("Todos", "*")
        ])
        if not filename or self.session or not self.port:
            return
        try:
            path = Path(filename)
            data = pack_image(path)
            name = path.stem[:12] + ".png"
            frames = make_frames(data, "preview.bin", "application/octet-stream")
            self.session = {"id": frames[0].transfer_id, "peer": peer, "stage": "offer",
                            "frames": frames, "deadline": time.monotonic() + 100}
            self.control(Kind.OFFER, name=name, size=len(data))
            self.status.set(f"Pedido enviado para {self.peers.get(peer, ('Heltec', 0))[0]}. Aguardando aceite…")
        except (OSError, ValueError) as exc:
            self.reset(f"Erro ao abrir imagem: {exc}")

    def reply(self, accepted: bool) -> None:
        self.accept.pack_forget()
        self.decline.pack_forget()
        if accepted:
            self.preview = Preview()
            self.photo = None
            self.view.configure(image="")
            self.session.update(stage="receive", data=bytearray(), sequence=0)
            self.control(Kind.ACCEPT)
            self.status.set("Pedido aceito. Aguardando a imagem…")
        else:
            self.session["stage"] = "declined"
            self.control(Kind.DECLINE)

    def on_frame(self, frame: Frame, now: float) -> None:
        kind = frame.type
        if kind == Kind.READY:
            if frame.transfer_id and frame.payload and not self.identity:
                self.identity = frame.transfer_id
                self.name.set(frame.payload.decode(errors="replace"))
                self.next_hello = now
                self.status.set("Procurando destinatários…")
            return
        if not self.identity and kind != Kind.ERROR:
            return
        if kind == Kind.HELLO:
            name = frame.payload.decode(errors="replace")
            if frame.transfer_id != self.identity and name:
                self.peers[frame.transfer_id] = (name, now + 45)
                self.update_peers()
            return
        if kind in (Kind.ACK, Kind.ERROR):
            if frame.transfer_id == 0 and kind == Kind.ERROR:
                raise ProtocolError(frame.payload.decode(errors="replace"))
            if self.pending is None:
                return
            outgoing, _ = self.pending
            if (frame.transfer_id, frame.sequence) != (outgoing.transfer_id, outgoing.sequence):
                return
            if kind == Kind.ERROR:
                raise ProtocolError(frame.payload.decode(errors="replace"))
            if frame.payload != bytes([outgoing.type]):
                return
            self.pending = None
            if outgoing.type == Kind.DECLINE:
                self.reset("Pedido recusado.")
            elif outgoing.type <= Kind.END:
                self.status.set(f"Enviando bloco {outgoing.sequence + 1}/{outgoing.total}…")
            return
        session = self.session
        if kind >= Kind.OFFER:
            info = json.loads(frame.payload)
            if not isinstance(info, dict) or info.get("to") != self.identity:
                return
            peer = info.get("from")
            if type(peer) is not int or not 0 < peer <= 0xFFFFFFFF:
                return
            if kind == Kind.OFFER and session is None:
                size = info.get("size")
                if type(size) is not int or not 0 < size <= 200_000:
                    return
                name = str(info.get("name", "imagem"))[:40]
                self.session = {"id": frame.transfer_id, "peer": peer, "stage": "ask",
                                "deadline": now + 75, "size": size, "name": name}
                sender = self.peers.get(peer, (f"Heltec {peer:08x}", 0))[0]
                self.status.set(f"{sender} quer enviar {name} ({size} bytes).")
                self.accept.pack(side="left", pady=4)
                self.decline.pack(side="left", pady=4, padx=6)
            elif session and (session["id"], session["peer"]) == (frame.transfer_id, peer):
                if kind == Kind.ACCEPT and session["stage"] == "offer":
                    session["stage"] = "sending"
                    session["deadline"] = now + 30
                    self.queue.extend(session["frames"])
                elif kind == Kind.DECLINE and session["stage"] == "offer":
                    self.reset("O destinatário recusou o pedido.")
                elif kind == Kind.SAVED and session["stage"] == "sending":
                    self.reset("Imagem salva no computador do destinatário.")
            return
        if session and session["stage"] == "receive" and session["id"] == frame.transfer_id:
            self.receive(frame, session, now)

    def receive(self, frame: Frame, session: dict, now: float) -> None:
        if frame.sequence != session["sequence"]:
            raise ProtocolError("Bloco fora de sequência")
        session["sequence"] += 1
        session["deadline"] = now + 45
        if frame.type == Kind.META and frame.sequence == 0:
            manifest = json.loads(frame.payload)
            if not isinstance(manifest, dict) or manifest.get("size") != session["size"]:
                raise ProtocolError("Tamanho diferente do pedido aceito")
            session.update(manifest=manifest, total=frame.total)
            return
        if frame.total != session.get("total"):
            raise ProtocolError("Total de blocos inválido")
        data = session["data"]
        if frame.type == Kind.DATA and 0 < frame.sequence < frame.total - 1:
            data.extend(frame.payload)
            if len(data) > session["size"]:
                raise ProtocolError("Imagem excede o tamanho anunciado")
            if self.preview.feed(frame.payload):
                self.photo = ImageTk.PhotoImage(self.preview.image)
                self.view.configure(image=self.photo)
            self.status.set(f"Recebendo bloco {frame.sequence + 1}/{frame.total}…")
            return
        if (frame.type != Kind.END or frame.sequence != frame.total - 1
                or len(data) != session["size"] or not self.preview.complete
                or hashlib.sha256(data).hexdigest() != session["manifest"].get("sha256")):
            raise ProtocolError("Imagem incompleta ou corrompida")
        folder = Path("received")
        folder.mkdir(exist_ok=True)
        path = folder / f"imagem-{session['id']:08x}.png"
        with path.open("xb") as output:
            try:
                self.preview.image.save(output, "PNG")
            except Exception:
                output.close()
                path.unlink()
                raise
        self.control(Kind.SAVED)
        self.session = None
        self.status.set(f"Imagem salva em {path.resolve()}")

    def tick(self) -> None:
        try:
            self.poll_bluetooth_tasks()
            if self.port:
                self.poll(time.monotonic())
        except serial.SerialException as exc:
            self.connect()
            self.reset(f"Conexão interrompida: {exc}")
        except (OSError, ValueError) as exc:
            self.reset(f"Transferência interrompida: {exc}")
        finally:
            self.root.after(30, self.tick)

    def poll_bluetooth_tasks(self) -> None:
        if self.scan_task and self.scan_task.done():
            task, self.scan_task = self.scan_task, None
            if self.transport.get() == "Bluetooth LE" and not self.port:
                try:
                    self.ble_devices = task.result()
                except Exception as exc:
                    self.status.set(f"Busca BLE falhou: {exc}")
                else:
                    self.ports.configure(values=list(self.ble_devices))
                    self.ports.set(next(iter(self.ble_devices), ""))
                    self.status.set("Selecione sua Heltec." if self.ble_devices else "Nenhuma Heltec BLE encontrada.")
        if self.connection_task and self.connection_task.done():
            task, self.connection_task = self.connection_task, None
            try:
                port = task.result()
            except Exception as exc:
                self.transport.configure(state="readonly")
                self.status.set(f"Conexão BLE falhou: {exc}")
            else:
                self.connected(port)

    def poll(self, now: float) -> None:
        for frame in self.decoder.feed(self.port.read(self.port.in_waiting or 1)):
            self.on_frame(frame, now)
        if not self.identity:
            if now >= self.identity_deadline:
                raise serial.SerialException("A placa não enviou seu ID. Confira a versão do firmware.")
            if now >= self.identity_retry:
                self.port.write(Frame(Kind.READY, 0, 0, 0).encode())
                self.identity_retry = now + 1
            return
        expired = [peer for peer, (_, deadline) in self.peers.items() if deadline <= now]
        for peer in expired:
            del self.peers[peer]
        if expired:
            self.update_peers()
        if self.session and self.session["deadline"] <= now:
            self.reset("Pedido ou transferência expirou. Qualquer prévia está incompleta.")
        if self.pending:
            if self.pending[1] <= now:
                raise ProtocolError("A Heltec não confirmou o bloco")
            return
        if self.queue:
            frame = self.queue.popleft()
            self.port.write(frame.encode())
            self.pending = frame, now + 18
            if self.session and self.session["stage"] == "sending":
                self.session["deadline"] = now + 30
        elif now >= self.next_hello and not self.session:
            announcement = Frame(Kind.HELLO, self.identity, 0, 0, self.name.get().encode())
            self.port.write(announcement.encode())
            self.next_hello = now + random.uniform(7, 12)


def main() -> None:
    root = tk.Tk()
    Desktop(root)
    root.mainloop()


if __name__ == "__main__":
    main()
