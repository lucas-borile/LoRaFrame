# Protocolo LIP/1

O **LoRa Image Protocol v1** usa a mesma representação sobre serial e LoRa.
Todos os inteiros multibyte são little-endian.

## Frame

| Campo | Bytes | Descrição |
|---|---:|---|
| magic | 2 | `LI` (`0x4c 0x49`) |
| version | 1 | `1` |
| type | 1 | tipo abaixo |
| transfer_id | 4 | identificador aleatório não zero |
| sequence | 2 | sequência, iniciando em zero |
| total | 2 | total de frames da transferência |
| payload_length | 1 | 0–192 |
| payload | N | conteúdo |
| crc32 | 4 | CRC-32 IEEE do cabeçalho (sem magic) + payload |

Tamanho máximo: 209 bytes, abaixo do limite de pacote do SX1262.

## Tipos

| Valor | Nome | Uso |
|---:|---|---|
| `0x01` | META | manifesto JSON UTF-8 |
| `0x02` | DATA | fragmento da imagem |
| `0x03` | END | fim da transferência |
| `0x04` | ACK | confirma `(transfer_id, sequence)` |
| `0x05` | ERROR | erro textual curto |
| `0x06` | READY | consulta e resposta de identidade, somente na conexão local |
| `0x07` | HELLO | anúncio com nome em UTF-8 e ID do aplicativo em `transfer_id` |
| `0x08` | OFFER | pedido com endereço lógico, nome e tamanho |
| `0x09` | ACCEPT | autorização para começar a transferência |
| `0x0a` | DECLINE | recusa do pedido |
| `0x0b` | SAVED | aplicativo receptor verificou e salvou a imagem |

O `META` ocupa a sequência zero. O campo `total` inclui META, todos os DATA e
END. O manifesto possui `name`, `size`, `sha256` e `mime`.

## Confiabilidade

- ACK por frame;
- timeout padrão de 1500 ms;
- até 5 tentativas;
- duplicatas são confirmadas novamente, mas não encaminhadas ao computador;
- CRC inválido é descartado silenciosamente.

O CRC detecta corrupção, mas não é proteção criptográfica.

## Sessão desktop

HELLO é periódico, sem ACK. OFFER, ACCEPT, DECLINE e SAVED carregam JSON com
`from` e `to` e usam o mesmo identificador da transferência de imagem.
O firmware inclui o tipo confirmado no payload de ACK para distinguir
mensagens de controle e dados que compartilham ID e sequência.

Após ACCEPT, META, DATA e END transportam a prévia progressiva. O conteúdo
começa com largura e altura (uint16), seguidas de unidades JPEG de tamanho
prefixado (uint16). A primeira unidade é a miniatura. As demais são faixas
de até 48 linhas da imagem final, de cima para baixo. O receptor verifica
SHA-256 do fluxo antes de salvar a composição em PNG e responder SAVED.

## Conexão local USB ou BLE

O app consulta a placa com um READY vazio e ID zero. A placa responde com
READY, ID persistido em `transfer_id` e nome UTF-8 no payload. Esse mesmo
ID identifica o anúncio HELLO entre placas.
A sequência da resposta READY é zero quando o BLE inicializou, ou contém
o código da etapa de inicialização que falhou.

No BLE, o serviço é `7ac30001-bdaf-4eef-a4cf-23eaab2c9150`. A característica
`7ac30002-bdaf-4eef-a4cf-23eaab2c9150` recebe escritas com resposta e a
`7ac30003-bdaf-4eef-a4cf-23eaab2c9150` envia notificações. Cada fragmento
tem um byte de índice iniciado em zero, com bit 7 indicando o último
fragmento, e até 19 bytes do frame LIP. A próxima mensagem começa no índice
zero, permitindo recuperar a sincronização após um fragmento perdido.

A escrita dos frames e a leitura de inicialização exigem uma conexão BLE
criptografada e autenticada. A Heltec exibe um código SMP de seis dígitos
no OLED e o usuário o digita no diálogo do sistema operacional. A proteção
vale para o trecho BLE entre computador e Heltec.

