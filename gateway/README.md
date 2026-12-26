# WhatsApp Gateway

Serviço Node.js independente que conecta o WhatsApp por meio do Baileys e encaminha mídias autorizadas para a API FastAPI.

## Requisitos

- Node.js 20 ou superior.
- API Python iniciada e acessível.
- `INTERNAL_API_TOKEN` igual ao valor configurado no backend.
- JID do grupo autorizado configurado em `AUTHORIZED_GROUPS`.

## Instalação local (Windows PowerShell)

Na pasta `gateway`:

```powershell
npm install
Copy-Item .env.example .env
```

Preencha `INTERNAL_API_TOKEN` e `AUTHORIZED_GROUPS` no arquivo `.env`. O token deve corresponder ao segredo usado pela API Python. Não compartilhe nem versione esse arquivo. Sem JID autorizado, nenhum grupo será processado.

## Execução

Com a API Python já iniciada:

```powershell
npm start
```

Na primeira conexão, leia o QR Code exibido no terminal usando o WhatsApp do número dedicado ao bot. A sessão será armazenada no diretório definido por `BAILEYS_AUTH_DIR` (padrão: `.auth`) para reutilização nas próximas execuções.

## Pareamento pelo navegador (produção)

O Gateway pode disponibilizar uma página temporária para ler o QR Code do Baileys sem depender dos logs do container. A interface é servida pelo próprio processo Node.js em `/pairing` e consulta o estado a cada segundo. O QR exibido é atualizado quando o Baileys gera outro código e removido quando a conexão é estabelecida.

Configure no ambiente do serviço `gateway`:

```env
PAIRING_UI_TOKEN=um-segredo-longo-e-exclusivo
PAIRING_UI_PORT=3000
```

Use um segredo exclusivo para essa interface; não reutilize `INTERNAL_API_TOKEN`. Sem `PAIRING_UI_TOKEN`, a interface permanece desativada. Em produção, crie o token no gerenciador de senhas e configure-o como variável secreta no Dokploy.

O Compose expõe a porta interna `3000` somente para permitir o roteamento do Dokploy. No painel, associe um domínio HTTPS ao serviço `gateway`, porta de container `3000`, e abra:

```
https://SEU-DOMINIO/pairing
```

O navegador solicitará usuário e senha via autenticação HTTP Basic. O usuário pode ser qualquer texto; informe o valor de `PAIRING_UI_TOKEN` como senha. Não publique essa rota sem token e HTTPS. Após conectar, a página informa o sucesso e remove o QR da tela. Feche a página depois do pareamento.

A página e o endpoint de estado exigem autenticação, enviam cabeçalhos contra cache e não persistem QR Codes. O QR existe apenas em memória durante a conexão e não deve ser copiado, compartilhado ou registrado em logs. O token de pareamento não substitui a proteção de rede: mantenha o domínio restrito durante o procedimento de setup e remova o domínio/rota após autenticar, se não precisar dela continuamente.

## Localizar o JID de um grupo

Para listar os grupos dos quais a conta conectada participa e localizar o grupo configurado em `TARGET_GROUP_NAME`, pare o Gateway principal (`Ctrl+C`) e execute:

```powershell
npm run groups:list
```

O utilitário `src/scripts/list-groups.js` reutiliza a sessão definida em `BAILEYS_AUTH_DIR` (padrão `.auth`), chama `groupFetchAllParticipating()` e imprime cada nome com seu JID. Por padrão, procura o nome exato `PyStickerBot Grupo`; altere `TARGET_GROUP_NAME` no `.env` se necessário. Se houver exatamente uma correspondência, o JID é destacado. Se não houver correspondência ou o nome não for único, o utilitário informa o problema em vez de escolher um grupo arbitrariamente.

Copie o JID retornado para `AUTHORIZED_GROUPS`:

```env
AUTHORIZED_GROUPS=120363000000000000@g.us
```

O JID acima é apenas ilustrativo. A pasta `.auth` contém credenciais privadas e não deve ser versionada nem compartilhada. Execute o utilitário com o Gateway parado para evitar duas conexões simultâneas usando a mesma sessão.

## Comandos aceitos

Os comandos de criação devem estar explicitamente na legenda da própria mídia. `.help` é uma mensagem textual independente, aceita somente em grupos cadastrados em `AUTHORIZED_GROUPS`, e não exige nem processa mídia. A sintaxe canônica exige o ponto antes do modificador:

| Comando | Entrada | Comportamento |
| --- | --- | --- |
| `.make` | Imagem | Gera e envia sticker WebP estático. |
| `.make .clean` | Imagem | Remove o fundo e envia sticker WebP estático. |
| `.make .silent` | Vídeo MP4 | Gera e envia sticker WebP animado sem áudio. |
| `.make .sound` | Vídeo MP4 com faixa de áudio válida | Gera WebP animado e OGG/Opus e envia ambos como uma única figurinha sonora Baileys. |
| `.help` | Mensagem textual em grupo autorizado | Exibe a lista de comandos e menciona o solicitante quando o username está disponível. |

Comandos desconhecidos, opções incompatíveis e combinações não previstas são rejeitados. As formas antigas `.make clean`, `.make silent` e `.make sound` não são a sintaxe canônica. Comandos enviados como resposta/citação a outra mensagem ainda não estão implementados.

## Fluxo implementado

1. Baileys recebe eventos da conta conectada.
2. O Gateway ignora mensagens enviadas pela própria conta, eventos de histórico (`append`), mídias não suportadas, grupos fora de `AUTHORIZED_GROUPS` e mídias sem comando válido.
3. A allowlist de grupos é aplicada antes do download e de qualquer chamada HTTP. Se estiver vazia, nenhum grupo é autorizado.
4. Para uma mídia autorizada, o Gateway identifica `chat_id`, `sender_id` e `message_id`, valida o tamanho e baixa o arquivo.
5. O arquivo e os metadados são enviados como `multipart/form-data` para `POST /internal/v1/media`, com Bearer interno.
6. A API Python valida a requisição, armazena o original no Supabase, persiste o contexto do job no Redis e publica a tarefa no Celery; responde `202 Accepted` com `job_id`.
7. O Gateway acompanha `GET /internal/v1/jobs/{job_id}` por Polling HTTP.
8. Quando o job termina com sucesso, o Gateway baixa as saídas registradas por `GET /internal/v1/jobs/{job_id}/outputs/{output_id}`, usando autenticação Bearer.
9. Para sticker simples, envia o buffer WebP ao chat de origem. Para `.make .sound`, recupera também o OGG/Opus e chama `socket.sendMessage(jid, { sticker, sound })`, enviando os dois artefatos como uma única mensagem nativa do Baileys.
10. Quando o processamento falha, o Gateway registra a falha e não envia uma saída parcial nem substitui uma figurinha sonora por uma silenciosa.

O Redis e o Celery não são acessados diretamente pelo Gateway. Os arquivos binários permanecem no Supabase Storage; o Gateway recebe somente as saídas autorizadas pelo backend.

## Segurança e comportamento sem comando

- `AUTHORIZED_GROUPS` contém JIDs de grupos separados por vírgula; lista vazia significa default deny.
- Grupos fora da allowlist são descartados antes de baixar a mídia ou chamar a API.
- Dentro de grupos autorizados, somente mídias com comando explícito e válido na legenda são processadas.
- Em grupos autorizados, a mensagem textual exata `.help` responde com a lista de comandos; quando o username do remetente está disponível, a resposta inclui uma menção nativa vinculada ao participante. Essa resposta não chama a API Python nem cria job.
- `.help` não responde em DMs, grupos não autorizados, eventos de histórico ou mensagens enviadas pela própria conta.
- Imagens e vídeos sem comando são ignorados localmente: não há download, requisição à API Python, job Celery ou resposta no WhatsApp.
- O Gateway ignora mensagens da própria conta e eventos de histórico para evitar processamento retroativo/involuntário.
- A pasta `.auth`, tokens, QR Codes e credenciais não devem ser compartilhados nem versionados.

## Menção ao solicitante do comando `.help`

A resolução prioriza `message.key.participantUsername`, fornecido pelo Baileys junto à própria mensagem. Se esse campo estiver ausente ou inválido, consulta a cache em memória alimentada por `contacts.update`, considerando o JID/LID do remetente e, quando disponível, `participantAlt`. Se a cache também não resolver, o Gateway tenta `socket.fetchUsernames(senderId)` (Baileys 7.2.4) usando o identificador individual principal, priorizando o LID quando esse for o `participant` recebido.

A cache é volátil, não usa Redis e não precisa sobreviver a reinicializações. Atualizações explícitas de username são aplicadas; remoções explícitas limpam a entrada; atualizações parciais sem o campo `username` preservam o valor conhecido. Uma consulta ativa bem-sucedida também atualiza a cache. Se o WhatsApp confirmar username nulo, não houver correspondência ou a consulta falhar, a central é enviada sem menção; a consulta nunca bloqueia o envio da ajuda. O nome de exibição (`pushName`) não é usado como substituto. A menção sempre aponta para o identificador do remetente original da mensagem.

## Estado de validação — 18/12/2026

**Resultado manual: 6/6 cenários aprovados**, executados por uma participante externa em uma sessão real do WhatsApp.

| Cenário | Resultado observado | Status |
| --- | --- | --- |
| `.make` com imagem | Sticker WebP gerado e enviado ao chat de origem. | PASS |
| `.make .clean` com imagem | Sticker WebP com remoção de fundo (`clean: true`) enviado. | PASS |
| `.make .silent` com vídeo | WebP animado enviado sem artefato de áudio. | PASS |
| `.make .sound` com vídeo com áudio | Sticker e OGG/Opus enviados juntos em uma única mensagem; reprodução confirmada. | PASS |
| `.make .sound` com vídeo sem áudio | Job falhou com erro explícito; nenhum sticker silencioso foi enviado como fallback. | PASS |
| Imagem/vídeo sem comando | Mensagens ignoradas sem logs de processamento, chamadas HTTP ou jobs. | PASS |

### Evidências dos jobs

| Cenário | Job ID |
| --- | --- |
| Imagem estática | `f847bfb77430435fb39e35592c5ef6fa` |
| Remoção de fundo | `7159fd6f6668489e8c5ed06af78b1b10` |
| Vídeo silencioso | `462f731585934f068640e675767c0c30` |
| Figurinha sonora | `c2b44ce522c34a7695b130df1acc3960` |
| Vídeo sem áudio | `4a0e7c9b3a8146a495c086214b80a08a` |
| Mídia sem comando | Nenhum job criado, conforme esperado. |

O cenário sem comando não gera logs porque o descarte acontece localmente, antes do download e da comunicação com a API Python. A ausência de eventos no Gateway, Uvicorn e Celery é a evidência esperada desse comportamento.

**Importante:** os seis resultados acima são validações manuais de integração. Eles não significam que as suítes automatizadas foram executadas novamente em 18/12/2026. Os resultados automatizados anteriores estão registrados no histórico do README raiz.

## Testes automatizados

```powershell
npm test
```

Os testes automatizados cobrem extração de mídia, metadados, comandos, allowlist e o contrato do adaptador de figurinha sonora. A aprovação desses testes não substitui a validação real de envio e reprodução no WhatsApp.

## Contrato da figurinha sonora

A implementação usa a API nativa do Baileys 7.2.3:

```js
await socket.sendMessage(chatJid, {
  sticker: stickerBuffer,
  sound: soundBuffer,
});
```

O Baileys prepara e envia os dois arquivos na mesma mensagem, associa o `audioMessage` ao `stickerMessage` e envolve o conteúdo em `audioStickerMessage`. O helper oficial valida OGG/Opus ou MP4/M4A, tamanho máximo de 1.000.000 bytes e duração legível de até 30 segundos. Não é necessário montar protobuf ou adicionar manualmente `sound-sha256` ao EXIF para esse caminho de envio. Consulte o código da versão fixada: [sticker-sound.ts](https://github.com/WhiskeySockets/Baileys/blob/v7.2.3/packages/baileys/src/Utils/sticker-sound.ts) e [messages.ts](https://github.com/WhiskeySockets/Baileys/blob/v7.2.3/packages/baileys/src/Utils/messages.ts).

A validação real de 18/12/2026 confirmou que o fluxo principal usa a entrega composta e que o áudio é reproduzido no cliente WhatsApp testado. Isso não garante comportamento idêntico em todas as versões e clientes WhatsApp.

## Limitações e backlog

- Comandos enviados por resposta/citação ainda não são suportados.
- Recuperação automática de jobs acompanhados após reinicialização do Gateway ainda não foi implementada.
- Idempotência e prevenção de eventos/envios duplicados continuam pendentes.
- Retries com backoff, recuperação de tarefas interrompidas e monitoramento operacional continuam no backlog.
- A validação de grupos fora de `AUTHORIZED_GROUPS` em sessão real ainda deve ser registrada separadamente.
- O teste de upload acima de 15 MB e os cenários de concorrência ainda não foram concluídos.
