# Requisito — Entrega de figurinha sonora pelo WhatsApp

**Status:** Especificação inicial supersedida; implementação validada em sessão real do WhatsApp em 18/12/2026  
**Data:** 17/12/2026  
**Escopo:** Gateway Node.js + Baileys, contrato de saídas da API Python e validação ponta a ponta.

## 1. Contexto e evidências

O pipeline Python já processa vídeos MP4 e, quando existe faixa sonora, gera dois artefatos associados ao mesmo `job_id`:

- `sticker.webp`: animação WebP.
- `audio.ogg`: áudio OGG/Opus extraído.

Em 17/12/2026, o job `8c9b0dd73bc94d80aa0057d0b5960ff3` foi concluído pelo Celery. Os uploads de ambos os artefatos ao Supabase Storage retornaram HTTP 200. O Gateway consultou o job e recuperou a saída `sticker`, mas seu código atual seleciona somente `kind === 'sticker'` e envia apenas o WebP. A entrega de áudio não ocorreu.

O pipeline Python não deve ser refeito sem evidência de que a geração ou o contrato das saídas estejam incorretos.

## 2. Objetivo

Permitir que o Gateway entregue uma animação WebP com áudio associado como **uma única mensagem de figurinha sonora**, utilizando o formato de mensagem suportado pelo WhatsApp e pela versão instalada do Baileys.

Enviar a figurinha e o áudio como duas mensagens independentes não satisfaz o objetivo principal.

## 3. Descoberta técnica já realizada

A dependência do Gateway está fixada em `@whiskeysockets/baileys@7.2.3`.

A definição de protocolo de Baileys na tag `v7.2.3` contém:

- `Message.audioStickerMessage` (campo 134), um `FutureProofMessage`.
- `StickerMessage.audioMessage` (campo 26), que associa o áudio à mensagem de sticker.
- `StickerMessage.isAnimated`, para identificar a animação.

O código dessa versão inclui `Utils/sticker-sound.ts` e integra a opção pública `sound` ao fluxo de `sendMessage`. Ao receber `{ sticker, sound }`, o Baileys valida o áudio, prepara os uploads do sticker e do áudio, associa `audioMessage` ao `stickerMessage` e envolve o conteúdo em `audioStickerMessage` por meio de `wrapSoundSticker`.

Referências de implementação:
- [Baileys v7.2.3 — WAProto.proto](https://github.com/WhiskeySockets/Baileys/blob/v7.2.3/packages/proto/WAProto.proto)
- [Baileys v7.2.3 — sticker-sound.ts](https://github.com/WhiskeySockets/Baileys/blob/v7.2.3/packages/baileys/src/Utils/sticker-sound.ts)
- [Baileys v7.2.3 — messages.ts](https://github.com/WhiskeySockets/Baileys/blob/v7.2.3/packages/baileys/src/Utils/messages.ts)
- [Referência comunitária — formato de figurinha sonora](https://github.com/alexarlindo/wa-audio-sticker-bot/blob/main/docs/como-funciona.md)

A API nativa de envio composto foi identificada no código da versão instalada. Ainda é necessário validar o comportamento com os artefatos reais do PySticker Bot e confirmar a reprodução em uma sessão WhatsApp.

## 4. Comportamento funcional esperado

| Comando | Resultado esperado |
| --- | --- |
| `.make` | Em vídeo com áudio, entregar a figurinha sonora; sem áudio, entregar a animação normalmente. |
| `.make silent` | Entregar a animação sem áudio associado. |
| `.make sound` | Solicitar explicitamente a entrega da figurinha sonora; se não houver áudio, informar que não há faixa sonora disponível. |
| `.make clean` | Manter o comportamento de remoção de fundo para imagens; não altera a política de áudio de vídeos. |
| `.help` | Responder à mensagem textual de ajuda, sem exigir mídia. |

Os comandos acima descrevem o comportamento desejado. Os modificadores ainda precisam ser interpretados no Gateway e convertidos em opções explícitas no contrato com Python, quando aplicável.

## 5. Requisitos técnicos

### 5.1 Prova de conceito do formato

- [ ] Confirmar que a versão instalada de Baileys 7.2.3 aceita a montagem da mensagem composta sem patch improvisado.
- [x] Identificar o caminho nativo de preparação e upload dos dois arquivos: `socket.sendMessage(jid, { sticker, sound })`.
- [x] Confirmar no código Baileys 7.2.3 que `sendMessage` associa `StickerMessage.audioMessage` e aplica o envelope `Message.audioStickerMessage`.
- [x] Verificar o helper oficial: o caminho nativo `{ sticker, sound }` não exige adicionar manualmente `sound-sha256` ao EXIF. Manter os metadados de sticker já produzidos pelo pipeline.
- [ ] Validar que o áudio está em OGG/Opus e que o WebP é animado e compatível.
- [ ] Enviar a prova de conceito a um chat de teste e confirmar no WhatsApp que o som está associado ao sticker, não em uma segunda mensagem.

### 5.2 Restrições de mídia

As validações implementadas em `readStickerSound` no Baileys v7.2.3 são:

- Áudio OGG/Opus ou MP4/M4A; o pipeline atual produz OGG/Opus.
- Tamanho máximo do áudio: 1 MB.
- Duração máxima do áudio: 30 segundos.
- O WebP é preparado pelo fluxo de sticker do Baileys; confirmar em cliente real se a animação e os metadados atuais do pipeline são aceitos.
- Verificar também os limites de tamanho do WebP, dimensões, animação e compatibilidade em clientes reais; não assumir que o limite de mídia comum é suficiente.

Se o artefato atual ultrapassar os limites, registrar a evidência e propor ajuste específico no pipeline em outro requisito, em vez de alterar silenciosamente a saída existente.

### 5.3 Contrato Gateway ↔ Python

- [ ] Confirmar que a consulta do job expõe saídas identificáveis para sticker e áudio.
- [ ] Recuperar ambas as saídas usando os identificadores públicos do job e os endpoints internos autenticados existentes.
- [ ] Não expor caminhos privados do Supabase nem credenciais ao Gateway.
- [ ] Tratar vídeo sem áudio como um caso válido.
- [ ] Definir opções de comando estruturadas no Gateway; evitar lógica baseada em comparações frágeis de strings no backend.

### 5.4 Entrega e estado

- [ ] O Gateway deve enviar a figurinha sonora como uma única mensagem.
- [ ] Não enviar o áudio como mensagem separada como fallback silencioso.
- [ ] Se a construção ou entrega da figurinha sonora falhar, registrar a falha e informar o usuário sem declarar sucesso.
- [ ] Diferenciar processamento concluído de entrega confirmada.
- [ ] Garantir que o envio ao chat use o `chat_id` de origem do job.
- [ ] Evitar duplicar o envio em retries ou eventos repetidos.

## 6. Testes de aceitação

1. Vídeo com áudio válido dentro dos limites: uma única mensagem de figurinha sonora chega ao WhatsApp e reproduz o áudio associado.
2. Vídeo sem áudio: uma figurinha animada normal é enviada, sem erro.
3. `.make silent`: a animação é enviada sem áudio associado.
4. `.make sound` em vídeo com áudio: a figurinha sonora é enviada.
5. `.make sound` em vídeo sem áudio: o usuário recebe uma mensagem clara de ausência de áudio.
6. Áudio acima de 1 MB ou duração acima de 30 segundos: o caso é rejeitado ou tratado por política explícita, sem envio inválido.
7. Falha no download de qualquer artefato: não declarar entrega concluída.
8. Falha no envio pelo WhatsApp: registrar erro e não marcar job como entregue.
9. Testar em mais de um cliente WhatsApp, incluindo versão que suporte o recurso, para avaliar compatibilidade.
10. Confirmar que o áudio e o sticker são apresentados como uma única mensagem, e não como dois envios separados.

## 7. Fora de escopo

- Reescrever o processamento de imagens ou vídeos sem evidência de necessidade.
- Trocar Baileys ou atualizar sua versão como primeira tentativa.
- Implementar envio de áudio e sticker como duas mensagens separadas e chamar isso de figurinha sonora.
- Remover a integração legada da WhatsApp Cloud API nesta etapa.
- Implementar recuperação geral de jobs e monitoramento operacional, que permanecem no backlog próprio.

## 8. Sequência de implementação

1. Criar teste/prova de conceito isolada no Gateway com Baileys 7.2.3.
2. Validar a estrutura da mensagem e os metadados EXIF exigidos.
3. Fazer envio real a um chat de teste e coletar evidência visual/funcional.
4. Se aprovado, integrar download dos dois artefatos ao fluxo `handleIncomingMessage`.
5. Implementar parser dos comandos e política de áudio.
6. Adicionar testes unitários e de integração.
7. Atualizar README e roadmap somente após cada comportamento ser comprovado.

## 9. Critério de conclusão

O requisito só será considerado concluído quando um vídeo com som recebido pelo Gateway resultar em uma única mensagem de figurinha sonora reproduzível em uma sessão real do WhatsApp, com os comandos e cenários de falha cobertos pelos testes.


---

## Registro de conclusão e supersessão — 18/12/2026

A implementação foi concluída e validada manualmente em sessão real do WhatsApp. Esta especificação permanece no repositório como histórico da descoberta técnica e dos requisitos originais; não representa o estado atual nem deve ser usada como backlog ativo.

**Comandos canônicos atuais:**

- `.make`: imagem → sticker WebP estático.
- `.make .clean`: imagem → sticker WebP com remoção de fundo.
- `.make .silent`: vídeo MP4 → sticker WebP animado sem áudio.
- `.make .sound`: vídeo MP4 com áudio válido → sticker animado e áudio enviados juntos em uma única mensagem Baileys.

Os seis cenários manuais foram aprovados: sticker estático, remoção de fundo, vídeo silencioso, vídeo com áudio, rejeição de vídeo sem faixa de áudio no modo `.sound` e descarte de mídia sem comando. A reprodução do áudio associado ao sticker foi confirmada no cliente WhatsApp testado. Não há fallback silencioso para `.make .sound` quando o vídeo não contém áudio válido.

**Referências atuais:**
- [README principal](../../README.md) — comandos, arquitetura, evidências e roadmap.
- [README do Gateway](../../gateway/README.md) — comportamento implementado e resultados dos seis cenários.
- [Contrato de entrada Node.js ↔ Python](../architecture/node-python-contract.md).
- [Contrato de conclusão Node.js ↔ Python](../architecture/node-python-completion-contract.md).

Permanecem fora da conclusão deste requisito a recuperação de acompanhamentos após reinicialização do Gateway, idempotência, retries, compatibilidade ampla entre diferentes clientes WhatsApp e distinção operacional completa entre processamento concluído e entrega confirmada.
