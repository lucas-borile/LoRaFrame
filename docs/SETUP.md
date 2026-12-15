# Montagem e configuração

## Hardware

1. Conecte uma antena compatível em cada Heltec antes de energizar/transmitir.
2. Conecte uma placa ao MacBook e outra ao Windows por USB-C de dados.
3. Instale o driver CP210x apenas se a porta serial não aparecer.

A Heltec V3 integra ESP32-S3, rádio SX1262 e OLED. Não é necessário ligar os
dois computadores entre si nem fazer conexões em GPIO.

## Firmware

Instale VS Code e PlatformIO. Em `firmware/platformio.ini`, confirme:

```ini
-D LORA_FREQUENCY=915.0
-D LORA_BANDWIDTH=125.0
-D LORA_SPREADING_FACTOR=9
-D LORA_TX_POWER=14
```

Use somente uma frequência suportada pela variante impressa na placa/embalagem
e permitida no seu país. Os dois dispositivos precisam dos mesmos parâmetros.

Para compilar, gravar e monitorar:

```bash
cd firmware
pio run
pio run -t upload
pio device monitor
```

Se houver várias portas, use `upload_port = ...` no ambiente local (não faça
commit de portas específicas de uma máquina).

## Aplicativo

Os comandos são iguais nos dois sistemas, mudando apenas ativação do ambiente
virtual e nome da porta. Execute `lora-img ports` para descobrir a porta.

No macOS, prefira `/dev/cu.*`; no Windows, use `COMx`. Feche o monitor serial
do PlatformIO antes de abrir o aplicativo, pois apenas um processo pode usar a
porta por vez.

## Primeiro teste

Comece com placas próximas, potência moderada e uma imagem pequena. Rode o
receptor primeiro. Depois teste distâncias maiores, mantendo linha de visada e
registrando tempo, RSSI, SNR, tamanho e falhas.

