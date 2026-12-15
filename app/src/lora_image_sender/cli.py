from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .images import prepare_image
from .protocol import FrameType, ProtocolError
from .serial_link import SerialLink, available_ports
from .transfer import IncomingTransfer, make_frames


def command_ports(_: argparse.Namespace) -> int:
    ports = available_ports()
    if not ports:
        print("Nenhuma porta serial encontrada.")
        return 1
    for device, description in ports:
        print(f"{device}\t{description}")
    return 0


def command_send(args: argparse.Namespace) -> int:
    source = Path(args.image)
    if not source.is_file():
        raise FileNotFoundError(source)
    if args.no_resize:
        data, name, mime = source.read_bytes(), source.name, "application/octet-stream"
    else:
        data, name, mime = prepare_image(source, quality=args.quality), f"{source.stem}.jpg", "image/jpeg"
    frames = make_frames(data, name, mime)
    print(f"Enviando {name}: {len(data)} bytes em {len(frames)} frames")
    with SerialLink(args.port) as link:
        for index, frame in enumerate(frames, 1):
            link.send(frame)
            link.wait_for_ack(frame, args.timeout)
            print(f"\rProgresso: {index}/{len(frames)} ({index / len(frames):.0%})", end="", flush=True)
    print("\nTransferência confirmada.")
    return 0


def command_receive(args: argparse.Namespace) -> int:
    current: IncomingTransfer | None = None
    print(f"Aguardando imagem em {args.port}. Ctrl+C para sair.")
    with SerialLink(args.port) as link:
        for frame in link.frames():
            if frame.type == FrameType.META:
                current = IncomingTransfer(frame.transfer_id, frame.total)
                print(f"Recebendo transferência {frame.transfer_id:08x} ({frame.total} frames)")
            if current is None or frame.transfer_id != current.transfer_id:
                continue
            current.add(frame)
            if frame.type == FrameType.END:
                destination = current.finish(Path(args.output))
                print(f"Imagem salva em {destination}")
                if args.once:
                    return 0
                current = None
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lora-img", description="Transfere imagens por Heltec V3/LoRa")
    commands = parser.add_subparsers(dest="command", required=True)
    ports = commands.add_parser("ports", help="lista portas seriais")
    ports.set_defaults(func=command_ports)
    send = commands.add_parser("send", help="envia uma imagem")
    send.add_argument("image")
    send.add_argument("--port", required=True)
    send.add_argument("--quality", type=int, choices=range(20, 96), default=70, metavar="20..95")
    send.add_argument("--timeout", type=float, default=15.0)
    send.add_argument("--no-resize", action="store_true")
    send.set_defaults(func=command_send)
    receive = commands.add_parser("receive", help="recebe imagens")
    receive.add_argument("--port", required=True)
    receive.add_argument("--output", default="received")
    receive.add_argument("--once", action="store_true")
    receive.set_defaults(func=command_receive)
    return parser


def main() -> None:
    try:
        args = build_parser().parse_args()
        raise SystemExit(args.func(args))
    except (OSError, ProtocolError, TimeoutError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

