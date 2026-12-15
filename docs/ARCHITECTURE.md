# Arquitetura

## Visão geral

O computador é responsável pelo arquivo, compressão, progresso e persistência.
O firmware implementa uma ponte confiável entre a serial USB e o rádio.

```text
┌──────────────┐  serial binária  ┌──────────────┐
│ App Python   │◄───────────────►│ Heltec V3 A │
│ CLI / codec  │                  │ ESP32-S3     │
└──────────────┘                  │ SX1262       │
                                  └──────┬───────┘
                                         │ LoRa P2P
                                  ┌──────┴───────┐
┌──────────────┐  serial binária  │ Heltec V3 B │
│ App Python   │◄───────────────►│ ESP32-S3     │
│ receiver     │                  │ SX1262       │
└──────────────┘                  └──────────────┘
```

## Responsabilidades

| Camada | Responsabilidade |
|---|---|
| Aplicativo | prepara imagem, cria manifesto, fragmenta, reconstrói e salva |
| Serial | frames binários com sincronização, tamanho e CRC-32 |
| Firmware | fila um frame, envia, espera ACK, repete e encaminha recebidos |
| LoRa | transporte ponto a ponto half-duplex via SX1262 |

O primeiro bloco (`META`) contém um manifesto JSON com nome, tamanho, SHA-256
e tipo MIME. Os blocos seguintes (`DATA`) contêm os bytes da imagem. `END`
confirma o encerramento lógico. Cada frame de dados recebe `ACK` no enlace.

## Fluxo de envio

1. O aplicativo abre a serial e aguarda `READY`.
2. Redimensiona/comprime a imagem, calcula SHA-256 e cria um `transfer_id`.
3. Envia `META`, blocos `DATA` e `END` sequencialmente.
4. Para cada frame, o firmware transmite e espera `ACK`; em timeout, repete.
5. O firmware remoto encaminha cada frame único ao aplicativo receptor.
6. O receptor valida quantidade, tamanho e SHA-256 antes de renomear o arquivo.

## Limitações conscientes do MVP

- stop-and-wait usa pouco da capacidade do enlace, mas é simples de depurar;
- apenas uma transferência por vez;
- sem criptografia/autenticação;
- parâmetros de rádio idênticos e compilados nos dois firmwares;
- a serial deve permanecer conectada durante toda a transferência.

## Evolução sugerida

1. validar perda e alcance com telemetria RSSI/SNR;
2. janela deslizante e ACK seletivo;
3. retomada de transferência interrompida;
4. interface gráfica e empacotamento (`.app`/`.exe`);
5. criptografia autenticada com pareamento explícito.

