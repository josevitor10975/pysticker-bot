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

## Primeiro fluxo implementado

1. Baileys recebe uma mensagem nova contendo imagem, áudio OGG/Opus ou vídeo MP4.
2. O gateway identifica `chat_id`, `sender_id` e `message_id`.
3. O arquivo é baixado e enviado como `multipart/form-data` para `POST /internal/v1/media`.
4. A API Python valida a requisição, persiste o contexto no Redis e publica a tarefa no Celery.
5. O gateway registra o `job_id` retornado pela API.

O gateway ignora mensagens enviadas pela própria conta, mensagens sem mídia suportada e eventos de histórico (`append`). Neste primeiro fluxo, o comando é lido da legenda; quando não há um comando `.make` explícito, utiliza `.make` por padrão.

Este serviço ainda não envia resultados ao WhatsApp. Callback, entrega de figurinhas e suporte a comandos enviados como resposta a outra mensagem ficam para etapas posteriores.

## Testes locais

```powershell
npm test
```

Os testes atuais cobrem a extração de mídias e metadados sem exigir uma sessão real do WhatsApp.
