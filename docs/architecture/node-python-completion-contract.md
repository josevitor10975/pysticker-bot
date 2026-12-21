# Contrato de conclusão Python ↔ Node.js — PySticker Bot

**Status:** Polling HTTP, download autenticado de saídas e entrega de sticker/figurinha sonora implementados; seis cenários manuais aprovados em sessão real do WhatsApp em 18/12/2026.  
**Escopo:** definir como o gateway Node.js + Baileys acompanha o processamento assíncrono e consulta o resultado de um job criado pelo backend Python.  
**Dependências:** contrato de entrada em [node-python-contract.md](./node-python-contract.md), contexto de jobs no Redis, Celery e Supabase Storage.

Este documento complementa o contrato de entrada. O endpoint `POST /internal/v1/media` continua responsável por aceitar a mídia e retornar `202 Accepted`. A resposta 202 não significa que o processamento terminou nem que o resultado foi entregue ao WhatsApp.

## 1. Objetivos e decisões

O fluxo de conclusão deve:

- Permitir que o gateway consulte o estado de um job sem acessar diretamente Redis ou Celery.
- Preservar a associação entre `job_id` e a mensagem/chat que originou o processamento.
- Suportar processamento assíncrono enquanto o gateway permanece ativo.
- Distinguir o estado do processamento do estado de entrega pelo WhatsApp.
- Evitar expor caminhos privados do Supabase Storage ou credenciais de infraestrutura.

**Decisão arquitetural:** usar Polling HTTP. O gateway consulta periodicamente `GET /internal/v1/jobs/{job_id}` até receber um estado terminal (`completed` ou `failed`). Redis continua sendo um detalhe interno do backend Python para persistência do contexto do job; não haverá conexão Redis entre Node.js e Python.

## 2. Fluxo ponta a ponta

1. Baileys recebe uma mensagem e o gateway envia a mídia para `POST /internal/v1/media`.
2. Python valida a requisição, salva a entrada no Supabase, cria o contexto do job no Redis e enfileira a tarefa Celery.
3. Python retorna `202 Accepted` com o `job_id`.
4. O gateway inicia o Polling HTTP para `GET /internal/v1/jobs/{job_id}`.
5. Enquanto o estado for `queued` ou `processing`, o gateway aguarda o intervalo configurado e consulta novamente.
6. Quando o estado for `completed`, o gateway seleciona a saída `sticker` (`image/webp`) e solicita seu download autenticado ao backend Python.
7. Python valida que a saída pertence ao job concluído, recupera o objeto privado no Supabase Storage e transmite os bytes ao gateway.
8. Para jobs de sticker simples, o gateway envia o buffer WebP ao `chat_id` original usando `socket.sendMessage`.
9. Para `.make .sound`, o gateway recupera também a saída `audio` e chama `socket.sendMessage(jid, { sticker, sound })`, enviando os dois artefatos como uma única mensagem nativa Baileys.
10. Quando o estado for `failed`, o gateway registra a falha e encerra o acompanhamento sem enviar uma saída parcial.

O Polling HTTP não exige Consumer Groups, streams, confirmação de eventos ou conexão Redis no gateway. A implementação inicial acompanha jobs aceitos durante a execução atual do gateway; recuperação de jobs após reinicialização do gateway depende de persistência/recuperação de acompanhamentos e permanece fora deste escopo.

## 3. Estados do job

Estados de processamento permitidos:

| Estado | Significado | Comportamento do gateway |
| --- | --- | --- |
| `queued` | Job criado e tarefa enfileirada. | Continuar consultando. |
| `processing` | Worker está processando a mídia. | Continuar consultando. |
| `completed` | Processamento e persistência das saídas concluídos. | Encerrar Polling e registrar as saídas. |
| `failed` | Processamento falhou. | Encerrar Polling e registrar a falha. |

O estado é mantido pelo contexto do job no Redis, atualizado pelas tarefas Celery. O TTL original do contexto não deve ser estendido a cada consulta.

## 4. API interna de consulta

A rota exige o mesmo mecanismo de autenticação interna Bearer usado por `POST /internal/v1/media`.

### Consultar job

| Propriedade | Definição |
| --- | --- |
| Método | `GET` |
| Caminho | `/internal/v1/jobs/{job_id}` |
| Consumidor | Gateway Node.js |
| Resposta de sucesso | `200 OK` |

Exemplo de resposta durante o processamento:

```json
{
  "job_id": "8010c7931233426eb214f69ab5d049c9",
  "status": "processing",
  "media_type": "video",
  "command": ".make",
  "origin": {
    "chat_id": "5511999999999@s.whatsapp.net",
    "sender_id": "5511999999999@s.whatsapp.net",
    "message_id": "BAE5..."
  },
  "outputs": []
}
```

Exemplo de resposta para job concluído:

```json
{
  "job_id": "8010c7931233426eb214f69ab5d049c9",
  "status": "completed",
  "media_type": "video",
  "command": ".make",
  "origin": {
    "chat_id": "5511999999999@s.whatsapp.net",
    "sender_id": "5511999999999@s.whatsapp.net",
    "message_id": "BAE5..."
  },
  "outputs": [
    {
      "id": "sticker",
      "kind": "sticker",
      "mime_type": "image/webp",
      "filename": "sticker.webp"
    },
    {
      "id": "audio",
      "kind": "audio",
      "mime_type": "audio/ogg",
      "filename": "audio.ogg"
    }
  ]
}
```

A lista `outputs` é derivada pelo backend a partir dos objetos gerados. Ela contém somente identificadores e metadados públicos necessários à integração; nunca deve incluir bucket, chave ou caminho privado do Storage. A lista pode estar vazia enquanto o job está em andamento ou quando falha. Os arquivos binários ainda não são baixados por esta rota.

### Baixar saída gerada

| Propriedade | Definição |
| --- | --- |
| Método | `GET` |
| Caminho | `/internal/v1/jobs/{job_id}/outputs/{output_id}` |
| Consumidor | Gateway Node.js |
| Autenticação | Bearer interno |
| Resposta de sucesso | `200 OK` com bytes e MIME da saída |

O backend só permite baixar uma saída registrada no contexto de um job com estado `completed`. O identificador público é resolvido para um nome de arquivo conhecido pelo backend; o cliente não fornece caminho de Storage. O arquivo é recuperado do bucket privado e transmitido em uma resposta HTTP, sem URL assinada nem exposição das credenciais do Supabase.

Saídas suportadas:
- `sticker` → `sticker.webp`, `image/webp`.
- `audio` → `audio.ogg`, `audio/ogg`.

Para `.make .sound`, ambas as saídas são obrigatórias e devem pertencer ao mesmo job concluído. O Gateway recupera os dois buffers e os envia juntos em uma única chamada `socket.sendMessage(jid, { sticker, sound })`; não deve enviar o áudio como mensagem independente nem fazer fallback para sticker silencioso.

Erros adicionais:
| HTTP | Situação |
| --- | --- |
| `409 Conflict` | Job ainda não está concluído. |
| `404 Not Found` | Saída não pertence ao job ou não existe. |
| `503 Service Unavailable` | Contexto inválido ou falha ao recuperar o arquivo do Storage. |


### Erros esperados

| HTTP | Situação |
| --- | --- |
| `401 Unauthorized` | Token ausente ou inválido. |
| `404 Not Found` | Job inexistente ou contexto expirado. |
| `503 Service Unavailable` | Redis indisponível ou contexto inválido. |

As respostas de erro devem ser JSON consistentes, sem detalhes internos sensíveis.

## 5. Polling no gateway

- O gateway consulta a rota usando o token interno Bearer.
- O intervalo inicial recomendado é de 2 segundos, configurável por variável de ambiente.
- Cada requisição deve possuir timeout HTTP.
- O gateway continua consultando somente nos estados `queued` e `processing`.
- `completed` e `failed` são estados terminais e encerram o Polling.
- O acompanhamento deve ter um limite máximo de duração para evitar loops indefinidos.
- Erros HTTP transitórios e indisponibilidade da API devem ser registrados; retries/backoff mais sofisticados poderão ser adicionados depois.
- O gateway não deve registrar tokens, conteúdo privado ou caminhos internos do Storage.

O Polling é uma estratégia de consulta, não uma garantia de entrega. Se o gateway for encerrado durante o processamento, o acompanhamento em memória será interrompido. A recuperação após reinicialização exigirá persistir os `job_id` acompanhados ou implementar uma consulta de jobs pendentes em etapa futura.

## 6. Estado da entrega WhatsApp

O estado de processamento e o estado de entrega são conceitos distintos.

**Processamento:** `queued` → `processing` → `completed` ou `failed`.

**Entrega (etapa futura):** `pending` → `sending` → `delivered` ou `delivery_failed`.

Um job pode estar `completed` mesmo que o gateway esteja desconectado ou o envio ao WhatsApp falhe. Não alterar o status de processamento para representar falha de entrega.

O download autenticado das saídas e o envio pelo Baileys foram validados em sessão real em 18/12/2026, incluindo a figurinha sonora enviada em uma única mensagem e sua reprodução. O estado `completed` continua representando conclusão do processamento; a entrega ao WhatsApp é uma etapa posterior. Idempotência, rastreamento persistente de entrega e recuperação após reinicialização permanecem pendentes.

## 7. Segurança e limites de responsabilidade

### Gateway Node.js + Baileys

- Enviar a mídia e os metadados de origem para a API interna.
- Consultar o job usando o `job_id` retornado pelo POST.
- Continuar consultando até um estado terminal ou até o limite de acompanhamento.
- Baixar saídas por `GET /internal/v1/jobs/{job_id}/outputs/{output_id}` usando o token interno.
- Enviar a saída WebP como sticker ao `chat_id` retornado pelo backend.
- Para `.make .sound`, recuperar também a saída OGG/Opus e enviá-la junto do sticker em uma única mensagem Baileys.
- Não acessar Redis, Celery ou Supabase diretamente e não inferir caminhos de Storage.

### Backend Python

- Manter o contexto e os caminhos privados das saídas.
- Atualizar os estados do job durante o processamento.
- Autenticar consultas.
- Retornar somente metadados públicos das saídas, sem caminhos privados.
- Autorizar o download somente de saídas registradas em jobs concluídos e transmitir os bytes do Storage privado.
- Responder com erro sanitizado quando Redis, contexto ou Storage estiverem indisponíveis.

### Infraestrutura

- Redis permanece interno ao backend Python e ao Celery.
- Supabase Storage permanece privado; o segredo do Supabase fica somente no backend.
- O gateway recebe apenas o token interno necessário para chamar a API.
- Usar HTTPS quando a comunicação ocorrer fora da máquina local.
- O contexto do job possui TTL configurado pelo backend; consultas não devem renovar esse TTL.

## 8. Arquivos previstos para implementação

### Backend Python

- `app/api/internal.py` — endpoint autenticado de consulta do job.
- `app/services/job_context_store.py` — leitura do contexto persistido; reutilizar a implementação existente.
- `tests/test_internal_api.py` — autenticação, estados, job inexistente e indisponibilidade do Redis.

### Gateway Node.js

- `gateway/src/python-api.js` — cliente HTTP para consultar o estado do job.
- `gateway/src/config.js` — intervalo e limite de duração do Polling.
- `gateway/src/whatsapp.js` — iniciar e encerrar acompanhamento após o aceite da mídia.
- `gateway/test/` — testes do cliente HTTP e do tratamento dos estados.

Os nomes acima indicam os pontos de alteração; a implementação deve respeitar a estrutura real do repositório e evitar duplicar responsabilidades.

## 9. Critérios de aceite

- [ ] `GET /internal/v1/jobs/{job_id}` exige autenticação Bearer.
- [ ] A rota retorna `queued`, `processing`, `completed` ou `failed` conforme o contexto persistido.
- [ ] A rota retorna origem e metadados tipados das saídas sem expor caminhos privados.
- [ ] Job inexistente ou expirado retorna `404`.
- [ ] Token ausente/inválido retorna `401`.
- [ ] Indisponibilidade do Redis retorna `503` sanitizado.
- [x] Gateway consulta periodicamente até um estado terminal (validado em sessão real).
- [x] Gateway encerra o Polling em `completed` e `failed` (validado em sessão real).
- [x] Testes automatizados anteriores cobrem a rota e o cliente HTTP de Polling (16 testes Node.js e 135 testes Python aprovados em 16/12/2026; não reexecutados nesta validação manual).
- [x] Download autenticado de saída registrada, com validação de job concluído e sem expor caminho privado.
- [x] Gateway baixa WebP e chama Baileys para enviar sticker ao chat original.
- [x] Validação manual real do envio de sticker estático, animação silenciosa e figurinha sonora pelo WhatsApp (18/12/2026). A execução automatizada mais recente não foi repetida nesta rodada.
- [x] A limitação de recuperação após reinicialização do gateway está documentada; a implementação da recuperação continua pendente.

## 10. Fora do escopo imediato

- Implementar o contrato de entrada `POST /internal/v1/media`, já implementado.
- Enviar o áudio OGG/Opus junto da animação como uma única figurinha sonora pelo Baileys.
- Persistir acompanhamentos ativos e recuperar jobs após reinicialização do gateway.
- Garantir que o WhatsApp aceite sticker e áudio como uma única figurinha sonora sincronizada.
- Implementar entrega exatamente-uma-vez sem suporte explícito do destino.

Este documento define o contrato de acompanhamento por Polling HTTP e recuperação das saídas. A entrega composta de figurinha sonora foi validada manualmente em 18/12/2026; os critérios ainda pendentes dizem respeito a recuperação, automação e confiabilidade, não à ausência de suporte ao áudio sticker.


---

## Registro de implementação — 18/12/2026

O fluxo de conclusão descrito neste contrato foi implementado e validado em sessão real do WhatsApp: Polling HTTP, consulta dos estados terminais, download autenticado das saídas, envio de sticker estático e entrega composta de figurinha sonora pelo Baileys. Os seis cenários manuais estão registrados no [README do Gateway](../../gateway/README.md).

Os itens que continuam pendentes são recuperação de acompanhamentos após reinicialização do Gateway, idempotência, retries/backoff, concorrência e observabilidade. A seção “Fora do escopo imediato” registra limites da implementação inicial; os itens de envio de áudio e figurinha sonora não estão mais pendentes.

O estado `completed` representa processamento e persistência das saídas concluídos; não constitui por si só uma confirmação de entrega pelo WhatsApp. A confirmação operacional de entrega ainda merece modelagem própria.
