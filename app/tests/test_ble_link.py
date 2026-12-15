from lora_image_sender.ble_link import Reassembler, chunks
from lora_image_sender.protocol import Frame, FrameType, MAX_PAYLOAD


def test_ble_reassembles_maximum_frame_with_binary_payload():
    original = Frame(FrameType.DATA, 42, 1, 3, bytes(range(MAX_PAYLOAD))).encode()
    fragments = list(chunks(original))
    receiver = Reassembler()
    assert all(len(fragment) <= 20 for fragment in fragments)
    for fragment in fragments[:-1]:
        assert receiver.feed(fragment) is None
    assert receiver.feed(fragments[-1]) == original


def test_ble_recovers_after_interrupted_frame():
    receiver = Reassembler()
    fragments = list(chunks(bytes(50)))
    assert receiver.feed(fragments[0]) is None
    assert receiver.feed(fragments[-1]) is None
    small = b"new"
    assert receiver.feed(next(chunks(small))) == small
