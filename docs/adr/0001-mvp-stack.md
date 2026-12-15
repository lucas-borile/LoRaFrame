# ADR 0001: Python, PlatformIO e RadioLib

Status: aceito — 2026-12-14

## Contexto

O aplicativo deve funcionar em macOS e Windows e o firmware deve controlar o
SX1262 da Heltec V3. O objetivo principal é estudo e depuração transparente.

## Decisão

Usar Python 3 + pyserial + Pillow no computador; Arduino/PlatformIO + RadioLib
no ESP32-S3. Usar protocolo binário próprio e LoRa ponto a ponto.

## Consequências

Python acelera o MVP e permite testes sem hardware, mas exige runtime e ainda
não fornece um executável nativo. RadioLib expõe o SX1262 diretamente e evita
dependência de LoRaWAN. Um protocolo próprio exige testes e versionamento, mas
torna fragmentação e retransmissão observáveis.

