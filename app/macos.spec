from pathlib import Path

analysis = Analysis([str(Path(SPECPATH) / "launcher.py")])
archive = PYZ(analysis.pure)
executable = EXE(
    archive, analysis.scripts, [], exclude_binaries=True,
    name="LoRaImageSender", console=False,
)
files = COLLECT(executable, analysis.binaries, analysis.datas, name="LoRaImageSender")
app = BUNDLE(
    files, name="LoRaImageSender.app",
    bundle_identifier="io.lora-image-sender.desktop",
    info_plist={
        "NSBluetoothAlwaysUsageDescription": "Conecta o aplicativo à sua placa Heltec.",
    },
)
