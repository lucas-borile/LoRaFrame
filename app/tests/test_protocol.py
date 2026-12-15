import pytest

from lora_image_sender.protocol import Frame, FrameType, ProtocolError, StreamDecoder


def test_frame_round_trip():
    frame = Frame(FrameType.DATA, 123, 4, 10, b"abc")
    assert Frame.decode(frame.encode()) == frame


def test_crc_rejects_corruption():
    encoded = bytearray(Frame(FrameType.DATA, 123, 1, 2, b"abc").encode())
    encoded[-5] ^= 0xFF
    with pytest.raises(ProtocolError, match="CRC"):
        Frame.decode(encoded)


def test_stream_decoder_handles_noise_and_partial_frames():
    first = Frame(FrameType.META, 9, 0, 2, b"{}").encode()
    second = Frame(FrameType.END, 9, 1, 2).encode()
    decoder = StreamDecoder()
    assert decoder.feed(b"noise" + first[:5]) == []
    assert decoder.feed(first[5:] + second) == [Frame.decode(first), Frame.decode(second)]

