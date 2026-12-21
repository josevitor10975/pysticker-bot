# Contrato interno Node.js ↔ Python — PySticker Bot

**Status:** contrato funcional v2 implementado e validado nos seis cenários manuais de integração WhatsApp em 18/12/2026.  
**Escopo:** estabelecer a entrada HTTP do gateway Node.js + Baileys no backend FastAPI.  
**Referência do roadmap:** Etapa 2.4.

Este contrato descreve a fronteira entre os serviços. O gateway não deve conhecer Celery, Redis ou a estrutura interna do Supabase. Ele envia a mídia e os identificadores da mensagem de origem; o backend Python valida, armazena e enfileira o processamento.

## 1. Endpoint

| Propriedade | Definição |
| --- | --- |
| Método | `POST` |
| Caminho | `/internal/v1/media` |
| Content-Type | `multipart/form-data` |
| Resposta de aceite | `202 Accepted` |
| Consumidor | Gateway Node.js + Baileys |
| Responsável | API FastAPI |

O prefixo `/internal` deixa explícito que esta rota é destinada à comunicação entre serviços, não ao uso direto por participantes do WhatsApp.

O endpoint está implementado em `app/api/internal.py`. A integração real originada pelo Baileys foi validada em 18/12/2026 para imagem, remoção de fundo, vídeo silencioso, vídeo sonoro e falha controlada quando o vídeo não contém áudio válido.

## 2. Requisição

O gateway envia o arquivo como parte multipart. Não deve codificar a mídia em Base64 nem enviar bytes dentro de um JSON.

### Campos multipart

| Campo | Tipo | Obrigatório | Descrição |
| --- | --- | --- | --- |
| `file` | File | Sim | Arquivo de mídia recebido pelo WhatsApp. |
| `chat_id` | string | Sim | Identificador do chat de origem fornecido pelo Baileys. |
| `sender_id` | string | Sim | Identificador do remetente fornecido pelo Baileys. |
| `message_id` | string | Sim | Identificador da mensagem original no WhatsApp. |
| `command` | string | Não | Comando canônico interpretado pelo gateway. O endpoint Python aplica `.make` como valor padrão quando o campo é omitido; o Gateway Baileys, porém, só encaminha mídia após identificar um comando explícito válido na legenda. |

Os identificadores devem ser tratados como strings opacas. A API não deve tentar interpretar a estrutura interna dos IDs do WhatsApp.

O campo `media_type` **não é enviado separadamente**: o backend o determina a partir do MIME type validado do arquivo. Isso evita divergência entre o tipo declarado pelo gateway e o conteúdo recebido.

O `job_id` também **não é enviado pelo gateway**. Ele é gerado pelo backend Python, que é a autoridade sobre a criação e identificação dos jobs.

### Cabeçalhos

| Cabeçalho | Regra |
| --- | --- |
| `Authorization` | Obrigatório: `Bearer <token-compartilhado>`. |
| `Content-Type` | Gerado pelo cliente HTTP com o boundary multipart. |
| `Idempotency-Key` | Não faz parte da v1 inicial; deverá ser definido na etapa de idempotência da Etapa 3. |

O token compartilhado deve ser configurado por variável de ambiente nos dois serviços, nunca versionado ou registrado em logs. A implementação deverá comparar o token recebido com o segredo configurado e rejeitar chamadas sem credencial válida. Em ambientes expostos fora da máquina local, a comunicação deverá utilizar HTTPS.

## 3. Comandos e mídias aceitas

Cada comando representa uma única intenção de processamento e aceita somente o tipo de mídia definido nesta tabela. O comando determina a operação; a mídia precisa ser compatível com ela.

| Comando | Entrada obrigatória | Resultado esperado |
| --- | --- | --- |
| `.make` | Imagem | Sticker estático, sem áudio. |
| `.make .silent` | Vídeo MP4 | Sticker animado, sem áudio. |
| `.make .sound` | Vídeo MP4 com faixa de áudio válida | Sticker sonoro integrado ao WhatsApp, preservando o áudio. |
| `.make .clean` | Imagem | Sticker estático com remoção de fundo. |

Os comandos são distintos e não devem compartilhar comportamentos implícitos:

- `.make` não aceita vídeo e não deve inferir o formato de saída pelo tipo de mídia.
- `.make .silent` aceita vídeo e produz somente o sticker animado. Qualquer faixa de áudio presente no vídeo deve ser descartada.
- `.make .sound` exige vídeo com áudio válido. A ausência de áudio ou a falha na extração/normalização deve encerrar o job com erro explícito; **não pode haver fallback para `.make .silent`**.
- `.make .sound` deve produzir os artefatos necessários para o envio de uma única mensagem nativa pelo Baileys, contendo sticker e som. Não enviar sticker e áudio como mensagens independentes.
- `.make .clean` aceita somente imagem e não deve ser combinado com opções de vídeo.
- Comandos desconhecidos, opções combinadas não previstas ou sintaxe fora desta tabela devem ser rejeitados.

A sintaxe canônica inclui o ponto antes da opção: `.make .silent`, `.make .sound` e `.make .clean`. As formas antigas `.make silent`, `.make sound` e `.make clean` não fazem parte deste contrato.

### Tipos MIME e extensões

| MIME type | Tipo interno | Extensões aceitas | Uso |
| --- | --- | --- | --- |
| `image/jpeg` | `image` | `.jpg`, `.jpeg` | `.make`, `.make .clean` |
| `image/png` | `image` | `.png` | `.make`, `.make .clean` |
| `image/webp` | `image` | `.webp` | `.make`, `.make .clean` |
| `image/gif` | `image` | `.gif` | `.make`, `.make .clean` |
| `video/mp4` | `video` | `.mp4` | `.make .silent`, `.make .sound` |

Áudio OGG/Opus é um formato de saída do processamento sonoro, não uma entrada independente aceita por esses comandos. No fluxo `.make .sound`, o áudio deve ser extraído do vídeo recebido, validado e normalizado pelo backend.

O limite deve respeitar a configuração `MAX_UPLOAD_MB` do backend (atualmente configurada para 15 MB no ambiente do projeto). MIME type e extensão precisam ser compatíveis. Arquivos vazios ou acima do limite devem ser rejeitados. Para `.make .sound`, a presença de uma faixa de áudio deve ser verificada por inspeção do conteúdo do vídeo, não apenas pelo MIME type.

### Regras de entrada no Gateway

- Mídias recebidas sem um comando explícito e válido devem ser ignoradas; o gateway não pode iniciar processamento automático.
- O gateway deve associar o comando à mídia que o usuário respondeu/enviou, respeitando o contexto da mensagem original.
- O gateway deve rejeitar localmente combinações obviamente incompatíveis quando possível, mas o backend permanece responsável pela validação definitiva.
- Uma requisição inválida não deve criar job nem publicar tarefa Celery.

## 4. Resposta de aceite

Quando o arquivo e o comando forem validados, a mídia for armazenada no Supabase Storage e a tarefa Celery for publicada com sucesso, a API responde sem aguardar o worker:

**HTTP `202 Accepted`**

```json
{
  "status": "queued",
  "job_id": "generated-by-python",
  "media_type": "video",
  "command": ".make .sound"
}
```

O `job_id` é a referência pública de correlação do processamento. O identificador interno da tarefa Celery, os caminhos do Storage e as credenciais de infraestrutura não precisam ser expostos ao gateway.

**Importante:** HTTP 202 confirma apenas que a solicitação foi aceita e enfileirada. Não confirma que o processamento terminou nem que uma mensagem foi enviada ao WhatsApp.

## 5. Erros HTTP

A implementação deverá manter uma resposta JSON consistente, com um campo `detail` legível e sem stack traces ou segredos.

| HTTP | Situação |
| --- | --- |
| `400 Bad Request` | Arquivo vazio, metadado obrigatório ausente, comando desconhecido ou combinação comando/mídia incompatível. |
| `401 Unauthorized` | Token ausente ou inválido. |
| `413 Content Too Large` | Arquivo acima de `MAX_UPLOAD_MB`. |
| `415 Unsupported Media Type` | MIME type não permitido ou extensão incompatível. |
| `422 Unprocessable Entity` | Requisição multipart malformada ou campo obrigatório ausente, conforme validação do FastAPI. |
| `503 Service Unavailable` | Falha ao armazenar a mídia ou publicar a tarefa no Celery. |

A ausência de áudio em um vídeo enviado com `.make .sound` deve resultar em erro explícito do processamento. O job não pode ser convertido em sticker silencioso. O status HTTP inicial pode continuar sendo 202 se a ausência só puder ser detectada durante a execução assíncrona; nesse caso, o job deve terminar em estado de falha e o Gateway não deve enviar sticker.

Exemplo ilustrativo:

```json
{
  "detail": "O comando .make .sound exige um vídeo com faixa de áudio válida."
}
```

Os textos definitivos das respostas poderão acompanhar as mensagens já utilizadas por `MediaIntakeError`.

## 6. Responsabilidades por serviço

### Gateway Node.js + Baileys

- Receber eventos e identificar a mensagem que contém a mídia.
- Ignorar mídias sem comando explícito; nunca processá-las automaticamente.
- Interpretar somente os comandos canônicos e obter o arquivo associado ao comando.
- Enviar o arquivo e os metadados de origem para a API.
- Guardar o `job_id` retornado para correlação posterior.
- Consultar o resultado do job e baixar os artefatos necessários.
- Para `.make`, `.make .silent` e `.make .clean`, enviar somente o sticker.
- Para `.make .sound`, exigir sticker e áudio válidos e enviá-los juntos em uma única mensagem Baileys (`{ sticker, sound }`).
- Não processar a mídia nem acessar diretamente Redis, Celery ou Supabase.

### Backend FastAPI

- Autenticar a chamada do gateway.
- Validar arquivo, MIME type, extensão, tamanho, comando e compatibilidade entre comando e mídia.
- Gerar o `job_id`.
- Reutilizar `app/services/media_intake.py` para upload e enfileiramento.
- Encaminhar a intenção de áudio explicitamente à tarefa de vídeo; a extração de áudio deve ser desabilitada por padrão.
- Para `.make .sound`, verificar a existência de áudio válido e falhar explicitamente se não houver faixa ou se a extração/normalização falhar.
- Associar os metadados de origem ao job, com persistência no Redis prevista na seção 2.5.
- Retornar HTTP 202 após o enfileiramento, sem aguardar o worker.

### Infraestrutura

- **Supabase Storage:** guarda os arquivos binários em `incoming/<job_id>/` e `generated/<job_id>/`.
- **Celery + Redis:** transportam e executam as tarefas; não recebem os bytes da mídia.
- **Redis (contexto do job):** deverá guardar a correlação entre `job_id` e `chat_id`, `sender_id`, `message_id`, tipo, comando e estado, conforme a seção 2.5.

## 7. Fora do escopo deste contrato

- Persistência e TTL do contexto no Redis: seção 2.5.
- Implementação do serviço Node.js e da sessão Baileys: estrutura inicial implementada em `gateway/`; validação local e sessão real pendentes.
- Integração real entre Baileys e `media_intake.py`: validada em sessão real em 18/12/2026 para os seis cenários documentados no README. A validação específica de grupos autorizados e não autorizados permanece no backlog.
- Callback de conclusão e envio dos resultados ao WhatsApp: seção 2.8.
- Idempotência, retries e recuperação de solicitações duplicadas: Etapa 3.

O callback de conclusão será um contrato separado entre Python e Node.js. A resposta HTTP 202 não deve ser interpretada como resultado final do job.

## 8. Critérios de validação

A integração só deverá ser considerada concluída depois que:

- [x] O endpoint e os campos multipart estiverem implementados conforme a especificação inicial.
- [x] A autenticação entre gateway e API estiver implementada no backend e no cliente Node.js.
- [x] `.make` com imagem retornar HTTP 202 e produzir sticker estático (validação real em 18/12/2026).
- [x] `.make .silent` com vídeo retornar HTTP 202 e produzir sticker animado sem áudio (18/12/2026).
- [x] `.make .sound` com vídeo com áudio válido produzir sticker e áudio para uma única mensagem Baileys, com reprodução confirmada (18/12/2026).
- [x] `.make .sound` com vídeo sem áudio terminar em falha explícita, sem fallback silencioso (18/12/2026).
- [x] `.make .clean` com imagem produzir sticker estático com fundo removido (18/12/2026).
- [ ] Todas as combinações incompatíveis e comandos desconhecidos serem rejeitados sem enfileirar jobs.
- [x] Mídias recebidas sem comando serem ignoradas pelo Gateway antes do download, HTTP e enfileiramento; confirmado em sessão real em 18/12/2026.
- [ ] MIME types, extensões e tamanho serem validados conforme esta especificação.
- [ ] Falhas de Storage e enfileiramento retornarem erro sem deixar objetos órfãos, quando a limpeza for possível.
- [x] Testes unitários do gateway cobrirem extração de mídia e metadados sem depender de uma sessão real do WhatsApp.
- [ ] Testes de integração do gateway cobrirem chamadas reais à API com sucesso e falhas.
- [x] A sessão Baileys enviar a figurinha sonora como uma única mensagem e a reprodução ser confirmada no aplicativo WhatsApp (18/12/2026).

Os itens marcados como concluídos acima foram verificados em sessão real do WhatsApp em 18/12/2026. O resultado comprova os seis cenários manuais descritos no README; não implica aprovação de cenários de concorrência, idempotência, recuperação ou limites de upload que continuam no backlog.
