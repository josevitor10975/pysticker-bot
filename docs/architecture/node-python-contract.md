# Contrato interno Node.js ↔ Python — PySticker Bot

**Status:** contrato v1 implementado no backend e consumido pelo gateway Node.js; validação automatizada local e integração com sessão real do WhatsApp ainda pendentes.  
**Escopo:** estabelecer a entrada HTTP do gateway Node.js + Baileys no backend FastAPI.  
**Referência do roadmap:** Etapa 2.4.

Este contrato descreve a fronteira entre os serviços. O gateway não deve conhecer Celery, Redis ou a estrutura interna do Supabase. Ele envia a mídia e os identificadores da mensagem de origem; o backend Python valida, armazena e enfileira o processamento.

## 1. Endpoint proposto

| Propriedade | Definição |
| --- | --- |
| Método | `POST` |
| Caminho | `/internal/v1/media` |
| Content-Type | `multipart/form-data` |
| Resposta de aceite | `202 Accepted` |
| Consumidor | Gateway Node.js + Baileys |
| Responsável | API FastAPI |

O prefixo `/internal` deixa explícito que esta rota é destinada à comunicação entre serviços, não ao uso direto por participantes do WhatsApp.

> **Estado:** implementado em `app/api/internal.py` e validado pelo Postman com imagem, áudio e vídeo. O gateway que consome este contrato está em `gateway/`; a chamada real originada pelo Baileys ainda precisa ser validada.

## 2. Requisição

O gateway envia o arquivo como parte multipart. Não deve codificar a mídia em Base64 nem enviar bytes dentro de um JSON.

### Campos multipart

| Campo | Tipo | Obrigatório | Descrição |
| --- | --- | --- | --- |
| `file` | File | Sim | Arquivo de mídia recebido pelo WhatsApp. |
| `chat_id` | string | Sim | Identificador do chat de origem fornecido pelo Baileys. |
| `sender_id` | string | Sim | Identificador do remetente fornecido pelo Baileys. |
| `message_id` | string | Sim | Identificador da mensagem original no WhatsApp. |
| `command` | string | Não | Comando interpretado pelo gateway. Ausente equivale a `.make`. |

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

## 3. Mídias aceitas

A validação deve permanecer centralizada em `app/services/media_intake.py`, evitando duplicar regras no endpoint.

| MIME type | Tipo interno | Extensões aceitas |
| --- | --- | --- |
| `image/jpeg` | `image` | `.jpg`, `.jpeg` |
| `image/png` | `image` | `.png` |
| `image/webp` | `image` | `.webp` |
| `image/gif` | `image` | `.gif` |
| `audio/ogg` | `audio` | `.ogg` |
| `video/mp4` | `video` | `.mp4` |

O limite deve respeitar a configuração `MAX_UPLOAD_MB` do backend (atualmente configurada para 15 MB no ambiente do projeto). MIME type e extensão precisam ser compatíveis. Arquivos vazios ou acima do limite devem ser rejeitados.

### Comandos aceitos pela entrada atual

- `.make` — comando padrão.
- `.make clean` — disponível somente para imagens.

Embora o gateway possa reconhecer os comandos `.make silent` e `.make sound` na interface WhatsApp, a entrada compartilhada atual ainda não os aceita. Eles só deverão ser adicionados a este contrato quando o backend implementar e testar esse comportamento. Não anunciar suporte antes disso.

## 4. Resposta de aceite

Quando o arquivo for validado, enviado ao Supabase Storage e a tarefa Celery for publicada com sucesso, a API responde sem aguardar o worker:

**HTTP `202 Accepted`**

```json
{
  "status": "queued",
  "job_id": "generated-by-python",
  "media_type": "video",
  "command": ".make"
}
```

O `job_id` é a referência pública de correlação do processamento. O identificador interno da tarefa Celery, os caminhos do Storage e as credenciais de infraestrutura não precisam ser expostos ao gateway.

**Importante:** HTTP 202 confirma apenas que a solicitação foi aceita e enfileirada. Não confirma que o processamento terminou nem que uma mensagem foi enviada ao WhatsApp.

## 5. Erros HTTP

A implementação deverá manter uma resposta JSON consistente, com um campo `detail` legível e sem stack traces ou segredos.

| HTTP | Situação |
| --- | --- |
| `400 Bad Request` | Arquivo vazio, metadado obrigatório ausente ou comando inválido/incompatível. |
| `401 Unauthorized` | Token ausente ou inválido. |
| `413 Content Too Large` | Arquivo acima de `MAX_UPLOAD_MB`. |
| `415 Unsupported Media Type` | MIME type não permitido ou extensão incompatível. |
| `422 Unprocessable Entity` | Requisição multipart malformada ou campo obrigatório ausente, conforme validação do FastAPI. |
| `503 Service Unavailable` | Falha ao armazenar a mídia ou publicar a tarefa no Celery. |

Exemplo ilustrativo:

```json
{
  "detail": "Envie uma imagem JPEG, PNG, WebP ou GIF, um áudio OGG/Opus ou um vídeo MP4."
}
```

Os textos definitivos das respostas poderão acompanhar as mensagens já utilizadas por `MediaIntakeError`.

## 6. Responsabilidades por serviço

### Gateway Node.js + Baileys

- Receber eventos e identificar a mensagem que contém a mídia.
- Interpretar o comando e obter o arquivo.
- Enviar o arquivo e os metadados de origem para a API.
- Guardar o `job_id` retornado para correlação posterior.
- Não processar a mídia nem acessar diretamente Redis, Celery ou Supabase.

### Backend FastAPI

- Autenticar a chamada do gateway.
- Validar arquivo, MIME type, extensão, tamanho e comando.
- Gerar o `job_id`.
- Reutilizar `app/services/media_intake.py` para upload e enfileiramento.
- Associar os metadados de origem ao job, com persistência no Redis prevista na seção 2.5.
- Retornar HTTP 202 após o enfileiramento, sem aguardar o worker.

### Infraestrutura

- **Supabase Storage:** guarda os arquivos binários em `incoming/<job_id>/` e `generated/<job_id>/`.
- **Celery + Redis:** transportam e executam as tarefas; não recebem os bytes da mídia.
- **Redis (contexto do job):** deverá guardar a correlação entre `job_id` e `chat_id`, `sender_id`, `message_id`, tipo e estado, conforme a seção 2.5.

## 7. Fora do escopo deste contrato

- Persistência e TTL do contexto no Redis: seção 2.5.
- Implementação do serviço Node.js e da sessão Baileys: estrutura inicial implementada em `gateway/`; validação local e sessão real pendentes.
- Integração real entre Baileys e `media_intake.py`: validação ponta a ponta pendente.
- Callback de conclusão e envio dos resultados ao WhatsApp: seção 2.8.
- Idempotência, retries e recuperação de solicitações duplicadas: Etapa 3.

O callback de conclusão será um contrato separado entre Python e Node.js. A resposta HTTP 202 não deve ser interpretada como resultado final do job.

## 8. Critérios de validação

A integração só deverá ser considerada concluída depois que:

- [x] O endpoint e os campos multipart estiverem implementados conforme esta especificação.
- [x] A autenticação entre gateway e API estiver implementada no backend e no cliente Node.js.
- [ ] Requisições válidas para imagem, áudio e vídeo retornarem HTTP 202 e um `job_id`.
- [ ] MIME types, extensões, tamanho e comandos inválidos retornarem os erros previstos.
- [ ] Falhas de Storage e enfileiramento retornarem erro sem deixar objetos órfãos, quando a limpeza for possível.
- [x] Testes unitários do gateway cobrirem extração de mídia e metadados sem depender de uma sessão real do WhatsApp.
- [ ] Testes de integração do gateway cobrirem chamadas reais à API com sucesso e falhas.

Os itens marcados representam implementação no código; não comprovam uma conexão real com o WhatsApp. A integração ponta a ponta só será considerada operacional após a validação local com uma sessão Baileys.
