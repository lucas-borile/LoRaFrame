# MVP

## Objetivo

Demonstrar a transferência íntegra de uma imagem pequena entre macOS e Windows
por duas placas Heltec V3, sem internet ou Wi-Fi entre os computadores.

## Experiência no aplicativo desktop

1. Nos dois computadores, o usuário abre o aplicativo e escolhe a Heltec pela porta USB. As placas anunciam sua presença pelo rádio. O aplicativo lista os destinatários disponíveis pelo nome configurado no outro computador.
2. O remetente escolhe o destinatário e a imagem. O receptor vê um pedido com o nome do remetente, o nome do arquivo e o tamanho. O envio da imagem começa após o aceite. Uma recusa ou um pedido expirado é exibido ao remetente.
3. Durante a transferência, o receptor vê uma prévia que ganha definição conforme chegam os dados. O remetente acompanha o progresso. Uma interrupção deixa a prévia marcada como incompleta.
4. Após a verificação de integridade, o receptor vê a imagem final e o aplicativo confirma o recebimento ao remetente.

### Proposta técnica

Usar o mesmo firmware nas duas placas e estender o protocolo com descoberta,
anúncios com identificador por dispositivo e pedidos endereçados. A lista de
destinatários expira quando uma placa deixa de anunciar presença. O aplicativo
desktop em Python compartilha o transporte serial com a CLI em macOS e Windows.

Para o primeiro protótipo visual, transmitir uma miniatura JPEG independente
após o aceite, seguida de faixas horizontais independentes da imagem em maior
resolução. O receptor exibe a miniatura e substitui cada região conforme a
faixa correspondente chega. Esse formato permite testar a renderização
progressiva sem depender da decodificação de um JPEG incompleto.

## Critérios de aceite

- firmware idêntico compila e roda nas duas placas;
- aplicativo identifica portas seriais nos dois sistemas;
- destinatário aparece na lista, pode ser selecionado e recebe um pedido;
- recusar ou deixar expirar o pedido impede o envio da imagem;
- a prévia muda em etapas visíveis antes de a transferência terminar;
- JPEG preparado de até 640×480 é recebido e salvo;
- SHA-256 recebido corresponde ao enviado;
- perda ocasional de pacote é recuperada por retransmissão;
- falha definitiva termina com mensagem clara, sem arquivo válido parcial.

## Fora do escopo inicial

- transmissão em tempo real, vídeo ou imagens grandes;
- múltiplos pares simultâneos;
- segurança para uso em produção;
- LoRaWAN, gateways ou nuvem;
- garantia de alcance específico.

## Plano de validação

| Etapa | Teste | Resultado esperado |
|---|---|---|
| 1 | testes Python sem hardware | codec e parser passam |
| 2 | cada placa via USB | frame READY aparece |
| 3 | ping/frame pequeno na bancada | ACK sem retransmissão |
| 4 | imagem pequena | hash e conteúdo iguais |
| 5 | distância gradual | medir tempo, RSSI e falhas |

