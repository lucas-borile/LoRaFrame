from pathlib import Path

from lora_image_sender.protocol import FrameType
from lora_image_sender.transfer import IncomingTransfer, make_frames


def test_transfer_reassembles_out_of_order(tmp_path: Path):
    data = bytes(range(256)) * 3
    frames = make_frames(data, "photo.jpg", transfer_id=42)
    transfer = IncomingTransfer(42, len(frames))
    transfer.add(frames[0])
    for frame in reversed(frames[1:-1]):
        transfer.add(frame)
    transfer.add(frames[-1])
    assert transfer.finish(tmp_path).read_bytes() == data


def test_make_frames_has_meta_data_and_end():
    frames = make_frames(b"hello", "x.jpg", transfer_id=1)
    assert [frame.type for frame in frames] == [FrameType.META, FrameType.DATA, FrameType.END]
    assert all(frame.total == 3 for frame in frames)

