from PIL import Image

from lora_image_sender.preview import Preview, pack_image
from lora_image_sender.protocol import MAX_PAYLOAD


def test_preview_appears_before_full_image(tmp_path):
    source = tmp_path / "source.png"
    Image.effect_noise((320, 240), 60).convert("RGB").save(source)
    data = pack_image(source)
    preview = Preview()
    rendered = []
    for start in range(0, len(data), MAX_PAYLOAD):
        if preview.feed(data[start:start + MAX_PAYLOAD]):
            rendered.append(preview.top)
    assert rendered[0] == 0
    assert len(rendered) >= 3
    assert preview.complete
    assert preview.image.size == (320, 240)
