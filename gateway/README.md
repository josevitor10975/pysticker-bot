# WhatsApp Gateway

Serviço Node.js independente que conecta o WhatsApp por meio do Baileys e encaminha mídias recebidas para a API FastAPI.

## Requisitos

- Node.js 20 ou superior.
- API Python iniciada e acessível.
- `INTERNAL_API_TOKEN` igual ao valor configurado no `.env` do backend.

## Instalação local (Windows PowerShell)

Na pasta `gateway`:

```powershell
npm install
Copy-Item .env.example .env
```

Preencha `INTERNAL_API_TOKEN` no arquivo `.env`. O valor deve corresponder ao segredo usado pela API Python. Não compartilhe nem versione esse arquivo.

## Execução

Com a API Python já iniciada:

```powershell
npm start
```

Na primeira conexão, leia o QR Code exibido no terminal usando o WhatsApp do número dedicado ao bot. A sessão será armazenada no diretório definido por `BAILEYS_AUTH_DIR` (padrão: `.auth`) para reutilização nas próximas execuções.

## Fluxo implementado

1. Baileys recebe uma mensagem nova contendo imagem, áudio OGG/Opus ou vídeo MP4.
2. O gateway identifica `chat_id`, `sender_id` e `message_id`.
3. O arquivo é baixado e enviado como `multipart/form-data` para `POST /internal/v1/media`.
4. A API Python valida a requisição, persiste o contexto no Redis e publica a tarefa no Celery.
5. O gateway registra o `job_id` retornado pela API e acompanha o job por Polling HTTP.
6. Quando o job termina, o gateway baixa a saída `sticker` (`image/webp`) pelo endpoint interno autenticado e envia a figurinha ao chat de origem.

O gateway ignora mensagens enviadas pela própria conta, mensagens sem mídia suportada e eventos de histórico (`append`). O comando é lido da legenda; quando não há um comando `.make` explícito, utiliza `.make` por padrão.

## Estado atual e limitações

- **Imagem → sticker WebP:** recebimento, processamento, download autenticado e envio validados em sessão real do WhatsApp em 16/12/2026.
- **Vídeo → WebP animado + OGG/Opus:** geração e armazenamento dos dois artefatos validados no backend em 17/12/2026. O Gateway ainda baixa e envia somente o WebP.
- **Figurinha sonora como uma única mensagem:** pendente de prova de conceito e integração. Não confundir com enviar o sticker e o áudio como duas mensagens separadas.
- **Comandos `.make silent` e `.make sound`:** ainda não são interpretados como opções de comportamento.
- **Comando `.help`:** mensagens textuais sem mídia são ignoradas.
- **Comandos por resposta/citação:** ainda não implementados.

A versão instalada é `@whiskeysockets/baileys@7.2.3`. O protocolo dessa versão inclui `Message.audioStickerMessage` e `StickerMessage.audioMessage`; a montagem, o upload associado e o envio real pelo Gateway ainda precisam de uma prova de conceito específica no projeto.

## Testes locais

```powershell
npm test
```

Os testes atuais cobrem a extração de mídias e metadados sem exigir uma sessão real do WhatsApp. Os testes de envio da figurinha sonora deverão incluir uma validação de integração com sessão real.
