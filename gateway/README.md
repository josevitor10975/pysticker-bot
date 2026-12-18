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

Preencha `INTERNAL_API_TOKEN` no arquivo `.env`. O valor deve corresponder ao segredo usado pela API Python. Configure também `AUTHORIZED_GROUPS` com o JID exato do grupo de teste, por exemplo `120363000000000000@g.us`. Não compartilhe nem versione esse arquivo. Sem JID autorizado, o Gateway não processará nenhum grupo.

## Execução

Com a API Python já iniciada:

```powershell
npm start
```

Na primeira conexão, leia o QR Code exibido no terminal usando o WhatsApp do número dedicado ao bot. A sessão será armazenada no diretório definido por `BAILEYS_AUTH_DIR` (padrão: `.auth`) para reutilização nas próximas execuções.

## Localizar o JID de um grupo

Para listar os grupos dos quais a conta conectada participa e localizar o grupo configurado em `TARGET_GROUP_NAME`, pare o Gateway principal (`Ctrl+C`) e execute:

```powershell
npm run groups:list
```

O utilitário `src/scripts/list-groups.js` reutiliza a sessão definida em `BAILEYS_AUTH_DIR` (padrão `.auth`), chama `groupFetchAllParticipating()` e imprime cada nome com seu JID. Por padrão, procura o nome exato `PyStickerBot Grupo`; altere `TARGET_GROUP_NAME` no `.env` se necessário. Se houver exatamente uma correspondência, o JID é destacado. Se não houver correspondência ou o nome não for único, o utilitário informa o problema em vez de escolher um grupo arbitrariamente.

Copie o JID retornado para `AUTHORIZED_GROUPS` no mesmo `.env`:

```env
AUTHORIZED_GROUPS=120363000000000000@g.us
```

O JID acima é apenas ilustrativo. A conta autenticada precisa participar do grupo para que ele apareça na listagem. A pasta `.auth` contém credenciais privadas e não deve ser versionada nem compartilhada. Execute o utilitário com o Gateway parado para evitar duas conexões simultâneas usando a mesma sessão.

## Fluxo implementado

1. Baileys recebe eventos da conta conectada; o Gateway só considera mensagens cujo `remoteJid` esteja em `AUTHORIZED_GROUPS`.
2. O Gateway exige uma mídia suportada e o comando `.make` explícito na legenda.
3. Somente depois dessas verificações identifica `chat_id`, `sender_id` e `message_id`, valida o tamanho e baixa o arquivo.
4. O arquivo é enviado como `multipart/form-data` para `POST /internal/v1/media`.
4. A API Python valida a requisição, persiste o contexto no Redis e publica a tarefa no Celery.
5. O gateway registra o `job_id` retornado pela API e acompanha o job por Polling HTTP.
6. Quando o job termina, o gateway baixa a saída `sticker` (`image/webp`) pelo endpoint interno autenticado e envia a figurinha ao chat de origem.

O gateway ignora mensagens enviadas pela própria conta, mensagens sem mídia suportada e eventos de histórico (`append`). A allowlist `AUTHORIZED_GROUPS` contém JIDs de grupos separados por vírgula; se estiver vazia, nenhum grupo é autorizado. Mensagens fora da allowlist são descartadas antes do download da mídia e antes de qualquer chamada HTTP. Dentro dos grupos autorizados, somente mídias com `.make` explícito na legenda são processadas; legendas comuns e mídias sem comando são ignoradas. Baileys continua recebendo eventos da conta conectada, mas o Gateway aplica esse filtro localmente.

## Estado atual e limitações

- **Imagem → sticker WebP:** recebimento, processamento, download autenticado e envio validados em sessão real do WhatsApp em 16/12/2026.
- **Vídeo → WebP animado + OGG/Opus:** geração e armazenamento dos dois artefatos validados no backend em 17/12/2026. O Gateway ainda baixa e envia somente o WebP.
- **Figurinha sonora como uma única mensagem:** adaptador e runner de POC implementados isoladamente; execução com arquivos reais e confirmação em cliente WhatsApp ainda pendentes. Não confundir com enviar o sticker e o áudio como duas mensagens separadas.
- **Comandos `.make silent` e `.make sound`:** ainda não são interpretados como opções de comportamento.
- **Comando `.help`:** mensagens textuais sem mídia são ignoradas.
- **Comandos por resposta/citação:** ainda não implementados.

A versão instalada é `@whiskeysockets/baileys@7.2.3`. O código dessa versão oferece o envio composto por `socket.sendMessage(jid, { sticker, sound })`, que associa `StickerMessage.audioMessage` e aplica o envelope `Message.audioStickerMessage`. O experimento está implementado em `src/experiments/audio-sticker/`; o envio real ainda precisa ser executado e verificado no WhatsApp.

## Testes locais

```powershell
npm test
```

Os testes atuais cobrem a extração de mídias, metadados e o contrato do adaptador de figurinha sonora sem exigir uma sessão real do WhatsApp. A aceitação e reprodução do sticker sonoro ainda exigem validação de integração em sessão real.


## Prova de conceito — figurinha sonora

Foi criado um experimento isolado em `src/experiments/audio-sticker/`. Ele não altera o fluxo normal de recebimento e envio do Gateway.

A implementação usa a API nativa do Baileys 7.2.3:

```js
await socket.sendMessage(chatJid, {
  sticker: stickerBuffer,
  sound: soundBuffer,
});
```

O Baileys prepara e envia os dois arquivos na mesma mensagem, associa o `audioMessage` ao `stickerMessage` e envolve o conteúdo em `audioStickerMessage`. O helper oficial valida OGG/Opus ou MP4/M4A, tamanho máximo de 1.000.000 bytes e duração legível de até 30 segundos. Não é necessário montar protobuf ou adicionar manualmente `sound-sha256` ao EXIF para esse caminho de envio. Consulte o código da versão fixada: [sticker-sound.ts](https://github.com/WhiskeySockets/Baileys/blob/v7.2.3/packages/baileys/src/Utils/sticker-sound.ts) e [messages.ts](https://github.com/WhiskeySockets/Baileys/blob/v7.2.3/packages/baileys/src/Utils/messages.ts).

### Testes automatizados

```powershell
npm test
```

Os testes cobrem o contrato do adaptador e garantem que sticker e áudio sejam passados juntos em uma única chamada `sendMessage`. Eles não comprovam a aceitação do WhatsApp nem a reprodução do som em um cliente real.

### Envio manual controlado

Coloque um WebP e um OGG/Opus de teste em arquivos locais. No `gateway/.env`, configure:

```env
AUDIO_STICKER_POC_CONFIRM=SEND
AUDIO_STICKER_TEST_CHAT_JID=5511999999999@s.whatsapp.net
AUDIO_STICKER_TEST_WEBP=./fixtures/sticker.webp
AUDIO_STICKER_TEST_OGG=./fixtures/sound.ogg
```

Substitua o JID e os caminhos por valores reais de um chat de teste e arquivos que você tenha revisado. O envio só ocorre quando `AUDIO_STICKER_POC_CONFIRM=SEND` está definido explicitamente.

Execute:

```powershell
npm run poc:audio-sticker
```

O runner usa a sessão Baileys configurada em `BAILEYS_AUTH_DIR` (padrão `.auth`) e envia uma única mensagem ao JID informado. A execução real ainda precisa ser feita e conferida visualmente/sonoramente em um cliente WhatsApp. A POC não está integrada ao fluxo principal nem prova compatibilidade em todos os clientes.
