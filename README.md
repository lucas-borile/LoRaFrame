# LoRa Image Sender

Projeto de estudo para transferir imagens entre um MacBook e um computador
Windows usando duas placas **Heltec WiFi LoRa 32 V3** como pontes USB–LoRa.

```text
MacBook ── USB ── Heltec V3 ))) LoRa ((( Heltec V3 ── USB ── Windows
   app                  firmware         firmware               app
```

> [!IMPORTANT]
> LoRa tem baixa taxa de dados. O aplicativo reduz e comprime a imagem antes
> do envio. Este projeto usa LoRa ponto a ponto, não LoRaWAN, e não substitui
> uma conexão de rede convencional.

## Estado do MVP

- [x] Arquitetura e protocolo documentados
- [x] Firmware PlatformIO para Heltec V3/SX1262
- [x] Aplicativo Python multiplataforma com CLI
- [x] Redimensionamento e compressão JPEG
- [x] Fragmentação, CRC-32, ACK e retransmissão
- [x] Testes unitários do protocolo no computador
- [ ] Teste de bancada com as duas placas físicas
- [ ] Interface gráfica (planejada após validar o enlace)

## Pré-requisitos

- 2 × Heltec WiFi LoRa 32 V3 da **mesma faixa de frequência**;
- 2 × antenas apropriadas (nunca transmita sem antena);
- cabos USB-C de dados;
- Python 3.10+ no macOS e Windows;
- VS Code + extensão PlatformIO para gravar o firmware.

## Início rápido

1. Confira na etiqueta se as duas placas são 433 MHz ou 868/915 MHz.
2. Ajuste `LORA_FREQUENCY` em `firmware/platformio.ini` para as duas placas.
3. Grave o mesmo firmware em ambas:

   ```bash
   cd firmware
   pio run -t upload
   ```

4. Instale o aplicativo em cada computador:

   ```bash
   cd app
   python -m venv .venv
   # macOS: source .venv/bin/activate
   # Windows PowerShell: .venv\Scripts\Activate.ps1
   python -m pip install -e .
   ```

5. Liste as portas e deixe o receptor aguardando:

   ```bash
   lora-img ports
   lora-img receive --port /dev/cu.usbserial-0001
   # Windows: lora-img receive --port COM5
   ```

6. No outro computador, envie uma imagem:

   ```bash
   lora-img send foto.jpg --port COM4
   ```

Use `--no-resize` para enviar os bytes originais (mais lento). Arquivos
recebidos são gravados em `received/` por padrão.

## Aplicativo desktop

Grave a versão atual do firmware nas duas Heltecs e reinstale o aplicativo
com `python -m pip install -e .` na pasta `app`. O Python precisa incluir
Tkinter. Confira com `python -m tkinter`.

1. Em cada computador, execute `lora-img-desktop`. Selecione **USB** ou **Bluetooth LE**, escolha sua Heltec e clique em **Conectar**. Para BLE, mantenha a Heltec alimentada e permita que o aplicativo use o Bluetooth do computador.
2. No remetente, selecione o destinatário descoberto e clique em **Escolher imagem…**.
3. No receptor, clique em **Aceitar**. A miniatura aparece primeiro e recebe faixas mais nítidas conforme chegam.
4. Ao concluir, o receptor salva um PNG em `received/` e informa o remetente.

Use duas placas por vez no mesmo canal e inicie um pedido por vez. O enlace
é aberto e o aceite serve para controlar o fluxo no aplicativo.

Cada placa gera um identificador aleatório no primeiro boot e o guarda na
flash (NVS). O nome `Heltec-XXXXXXXX` aparece no OLED, na busca BLE e em
**Seu nome** após a conexão, inclusive por USB. Reiniciar ou atualizar sem
apagar a NVS preserva esse nome. Use um computador por placa. Uma conexão BLE
ativa tem prioridade sobre a USB para os dados.

No primeiro pareamento BLE, digite no aviso do macOS ou Windows o código de
seis dígitos mostrado no OLED. O código muda a cada novo pareamento. O sistema
operacional pode reutilizar o vínculo em conexões posteriores. Caso haja um
vínculo antigo incompatível, remova-o nas configurações Bluetooth e pareie
de novo. O LED pulsa como uma chama durante o repouso e apaga durante o
pareamento ou a atividade de transferência.

Para gerar um novo pacote macOS, instale PyInstaller no mesmo ambiente do
app e execute `python -m PyInstaller --noconfirm app/macos.spec` na raiz do
projeto. No Windows, execute `app/build-windows.ps1` no PowerShell.

## Documentação

- [Arquitetura](docs/ARCHITECTURE.md)
- [Protocolo](docs/PROTOCOL.md)
- [Montagem e configuração](docs/SETUP.md)
- [Escopo e roteiro do MVP](docs/MVP.md)
- [Decisões técnicas](docs/adr/0001-mvp-stack.md)

## Segurança e legislação

Defina frequência, potência e duty cycle de acordo com a variante do rádio e
as regras locais. No Brasil, consulte as normas vigentes da Anatel antes de
transmitir. O protocolo do MVP não oferece criptografia nem autenticação;
qualquer receptor compatível na mesma configuração pode receber os dados.

## Desenvolvimento

O OLED da Heltec mostra a frequência, o estado do rádio e o bloco em trânsito.
`TX OK` e `RX OK` indicam conclusão no enlace LoRa. O aplicativo receptor
confirma a integridade da imagem ao salvá-la.

```bash
cd app
python -m pip install -e '.[dev]'
pytest
```

Contribuições são bem-vindas. Veja [CONTRIBUTING.md](CONTRIBUTING.md).

