# Contrato de conclusão Python ↔ Node.js — PySticker Bot

**Status:** proposta v1 — contrato para revisão e implementação.  
**Escopo:** definir como o backend Python comunica a conclusão (ou falha) de um processamento ao gateway Node.js + Baileys e como o gateway recupera e entrega os resultados ao chat de origem.  
**Dependências:** contrato de entrada em [node-python-contract.md](./node-python-contract.md), contexto de jobs no Redis, Celery e Supabase Storage.

Este documento complementa o contrato de entrada. O endpoint `POST /internal/v1/media` continua responsável por aceitar a mídia e retornar `202 Accepted`. A resposta 202 não significa que o processamento terminou nem que o resultado foi entregue ao WhatsApp.

## 1. Objetivos e decisões

O fluxo de conclusão deve:

- Notificar o gateway quando um job terminar com sucesso ou falhar.
- Preservar a associação entre `job_id` e a mensagem/chat que originou o processamento.
- Permitir que o gateway recupere o estado e os arquivos sem acessar diretamente Redis, Celery ou Supabase.
- Suportar reinicializações e períodos em que o gateway esteja desconectado.
- Evitar notificações perdidas, downloads arbitrários e reenvios desnecessários.
- Manter o estado do processamento separado do estado da entrega pelo WhatsApp.

**Decisão arquitetural:** usar Redis Streams como canal persistente de eventos Python → Node.js e endpoints HTTP internos autenticados para consultar jobs e baixar seus resultados. O evento contém metadados; os binários são recuperados pela API.

## 2. Fluxo ponta a ponta

1. Baileys recebe uma mensagem e o gateway envia a mídia para `POST /internal/v1/media`.
2. Python valida a requisição, salva a entrada no Supabase, cria o contexto do job no Redis e enfileira a tarefa Celery.
3. O worker processa a mídia e salva todas as saídas no Supabase Storage.
4. Depois que as saídas estiverem disponíveis, o backend atualiza o contexto do job e publica um evento no Redis Stream.
5. O gateway consome o evento usando um Consumer Group.
6. O gateway consulta `GET /internal/v1/jobs/{job_id}` para obter a origem, o estado e a lista tipada de saídas.
7. Para cada saída, o gateway solicita o conteúdo pelo endpoint autenticado de download.
8. O gateway envia os resultados ao `chat_id` original pelo Baileys.
9. Após tratar o evento e registrar o resultado da entrega, o gateway confirma o evento com `XACK`.

O gateway não deve inferir caminhos de Storage, consultar diretamente o Redis de jobs nem receber credenciais do Supabase.

## 3. Eventos Redis Streams

### Stream e Consumer Group

| Propriedade | Valor |
| --- | --- |
| Stream | `pysticker:jobs:completed:v1` |
| Consumer Group | `pysticker-gateway-v1` |
| Produtor | Backend Python / worker Celery |
| Consumidor | Gateway Node.js |
| Eventos | `job.completed`, `job.failed` |

O stream e o grupo devem ser criados de forma idempotente. O gateway deve consumir com `XREADGROUP`, confirmar com `XACK` somente depois de concluir o tratamento e recuperar mensagens pendentes de consumidores inativos com `XAUTOCLAIM` (ou mecanismo equivalente).

### Schema do evento

O ID atribuído pelo Redis Stream é o identificador único da ocorrência. O payload deve conter apenas metadados:

```json
{
  "schema_version": 1,
  "event_type": "job.completed",
  "job_id": "8010c7931233426eb214f69ab5d049c9",
  "status": "completed",
  "media_type": "video",
  "occurred_at": "2026-12-16T20:00:00Z"
}
```

Para falhas, `event_type` será `job.failed` e `status` será `failed`. Não incluir bytes, URLs temporárias, caminhos internos do Storage, tokens, stack traces ou dados sensíveis no evento. O gateway deve tratar versões desconhecidas do schema de forma segura, sem assumir que campos futuros existem.

O evento não precisa carregar `chat_id`, `sender_id` ou `message_id`: o gateway consulta o endpoint de job usando `job_id`. Isso mantém o evento pequeno e a API como fonte de verdade.

### Publicação e consistência

O evento só pode ser publicado depois que todos os arquivos de saída associados ao resultado estiverem disponíveis no Storage.

A atualização do estado final do job e a publicação do evento devem ser coordenadas atomicamente no Redis, por exemplo, com um script Lua que atualize o contexto e execute `XADD` na mesma operação. Isso pressupõe que o contexto e o stream estejam no mesmo Redis. Se a implementação não puder garantir essa atomicidade, deverá adotar um mecanismo de outbox/reconciliação e documentar a janela de falha; não deve declarar o fluxo como confiável apenas porque as duas operações foram executadas em sequência.

Retries do Celery não devem criar eventos logicamente duplicados para a mesma transição final. O gateway também deve ser idempotente, pois Redis Streams entrega pelo menos uma vez e um evento pode ser reprocessado.

## 4. Contexto do job e saídas tipadas

O contexto atual usa `output_objects` para armazenar caminhos de objetos. Para a integração de entrega, o contrato deve evoluir para uma lista `outputs` tipada. O backend mantém a associação entre cada `output.id` e o caminho privado real no Supabase; esse caminho não é fornecido pelo gateway.

Exemplo conceitual do contexto consultável:

```json
{
  "schema_version": 1,
  "job_id": "8010c7931233426eb214f69ab5d049c9",
  "chat_id": "5511999999999@s.whatsapp.net",
  "sender_id": "5511999999999@s.whatsapp.net",
  "message_id": "BAE5...",
  "media_type": "video",
  "command": ".make",
  "status": "completed",
  "created_at": "2026-12-16T19:59:40Z",
  "updated_at": "2026-12-16T20:00:00Z",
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
  ],
  "delivery": {
    "status": "pending"
  }
}
```

Os campos são ilustrativos. `outputs` pode estar vazio em jobs com falha. O conjunto de saídas depende do tipo de mídia e do resultado real do processamento; o gateway deve seguir a lista retornada pela API, não presumir que todo job produz os mesmos arquivos.

Tipos de saída previstos:

| Entrada | Saídas possíveis |
| --- | --- |
| Imagem | Sticker estático WebP |
| Áudio | Áudio OGG/Opus |
| Vídeo | Sticker animado WebP e áudio OGG/Opus quando houver áudio extraído |

A ordem das saídas deve ser estável e definida pelo backend. O contrato não afirma que sticker e áudio serão enviados como uma única figurinha sonora sincronizada; isso depende de suporte técnico específico do WhatsApp/Baileys e deverá ser validado separadamente.

## 5. API interna de consulta e download

Todas as rotas abaixo exigem o mesmo mecanismo de autenticação interna Bearer usado pelo contrato de entrada. As respostas não devem expor caminhos privados do Storage nem segredos.

### Consultar job

| Propriedade | Definição |
| --- | --- |
| Método | `GET` |
| Caminho | `/internal/v1/jobs/{job_id}` |
| Consumidor | Gateway Node.js |
| Resposta | `200 OK` |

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

Estados de processamento permitidos: `queued`, `processing`, `completed` e `failed`. Em caso de falha, a API pode retornar um código/mensagem de erro sanitizados; nunca deve retornar stack trace ou segredo.

### Baixar uma saída

| Propriedade | Definição |
| --- | --- |
| Método | `GET` |
| Caminho | `/internal/v1/jobs/{job_id}/outputs/{output_id}` |
| Consumidor | Gateway Node.js |
| Resposta | Binário da saída, com Content-Type e Content-Disposition apropriados |

O backend valida se o `output_id` pertence ao `job_id` informado e resolve internamente o caminho do objeto. O cliente não pode enviar caminho de arquivo, bucket ou chave do Storage. O download deve ser autenticado e transmitir o binário sem exigir que o gateway tenha acesso às credenciais do Supabase.

### Erros esperados

| HTTP | Situação |
| --- | --- |
| `401 Unauthorized` | Token ausente ou inválido. |
| `404 Not Found` | Job ou saída inexistente, ou saída não pertencente ao job. |
| `409 Conflict` | Job ainda não está concluído ou a saída ainda não está disponível. |
| `503 Service Unavailable` | Redis ou Storage indisponível. |

As respostas de erro devem ser JSON consistentes, sem detalhes internos sensíveis.

## 6. Estado da entrega WhatsApp

O estado de processamento e o estado de entrega são conceitos distintos.

**Processamento:** `queued` → `processing` → `completed` ou `failed`.

**Entrega:** `pending` → `sending` → `delivered` ou `delivery_failed`.

Um job pode estar `completed` mesmo que o gateway esteja desconectado ou o envio ao WhatsApp falhe. Não alterar o status de processamento para representar falha de entrega.

O gateway deve registrar a tentativa por `job_id` e `output_id`, preservando o resultado e os timestamps relevantes. Antes de reenviar uma saída após recuperação, deve consultar esse registro para evitar duplicações.

### Limite de garantia de entrega

O envio ao WhatsApp e o `XACK` do Redis Stream não participam de uma transação distribuída. Se o WhatsApp aceitar a mensagem e o processo Node.js cair antes do `XACK` ou antes de persistir o registro local da entrega, o evento poderá ser reprocessado e a mensagem poderá ser duplicada.

Portanto, o sistema deve buscar entrega idempotente e recuperação segura, mas não deve prometer *exactly-once delivery* sem uma chave de idempotência suportada pelo destino ou uma confirmação durável que permita reconciliar o envio. O comportamento para esse cenário precisa ser testado e documentado.

## 7. Segurança e limites de responsabilidade

### Gateway Node.js + Baileys

- Consumir eventos e correlacioná-los pelo `job_id`.
- Consultar o job e baixar somente as saídas listadas pela API.
- Enviar as saídas ao `chat_id` original usando Baileys.
- Registrar tentativas e resultados de entrega.
- Não acessar diretamente Celery, o contexto Redis do backend ou Supabase Storage.
- Não registrar tokens, conteúdo privado ou dados de autenticação em logs.

### Backend Python

- Manter o contexto e os caminhos privados das saídas.
- Publicar eventos após persistir o resultado.
- Autenticar consultas e downloads.
- Validar a relação entre job e saída, sem aceitar caminhos arbitrários.
- Manter o estado de processamento independente do estado de entrega.

### Infraestrutura

- Redis Streams e contexto de jobs devem usar a mesma instância Redis para a estratégia de atomicidade descrita, ou implementar outbox/reconciliação se isso não for possível.
- Supabase Storage permanece privado; o segredo do Supabase fica somente no backend.
- O gateway recebe apenas o token interno necessário para chamar a API.
- Usar HTTPS quando a comunicação ocorrer fora da máquina local.
- Definir retenção do stream, TTL do contexto e política de limpeza dos arquivos de acordo com a janela máxima de recuperação. O evento não deve sobreviver por mais tempo que os dados necessários para tratá-lo sem uma estratégia de recuperação alternativa.

## 8. Arquivos previstos para implementação

### Backend Python

- `app/services/job_context_store.py` — schema do contexto, saídas tipadas e atualização/publicação atômica.
- `app/tasks/media.py` — publicação dos eventos de conclusão e falha após o processamento e persistência das saídas.
- `app/api/internal.py` — endpoints de consulta de job e download de saída.
- `app/services/storage_service.py` — resolução e leitura de saídas privadas.
- `app/config.py` — configurações necessárias para stream, grupo/retention se aplicável e TTL.
- Testes unitários e de integração para eventos, consulta, download, falhas e retries.

### Gateway Node.js

- `gateway/src/config.js` — configuração de conexão Redis e consumo.
- `gateway/src/python-api.js` — consulta de job e download de saídas.
- `gateway/src/whatsapp.js` — envio das saídas ao chat de origem e registro do resultado.
- Novo módulo em `gateway/src/` para consumidor Redis Streams e recuperação de mensagens pendentes.
- `gateway/package.json` — cliente Redis compatível com a versão de Redis utilizada.
- Testes do consumidor, recuperação, idempotência e envio Baileys.

Os nomes acima indicam os pontos prováveis de alteração; a implementação deve respeitar a estrutura real do repositório e evitar duplicar responsabilidades.

## 9. Critérios de aceite

- [ ] Contexto do job contém saídas tipadas, sem expor caminhos privados ao gateway.
- [ ] Jobs concluídos publicam `job.completed` somente depois de todas as saídas estarem disponíveis.
- [ ] Jobs com falha publicam `job.failed` com metadados sanitizados.
- [ ] Atualização do estado final e publicação do evento são atômicas ou protegidas por outbox/reconciliação testada.
- [ ] Retries do Celery não geram efeitos finais duplicados.
- [ ] Consumer Group do gateway lê, confirma e recupera mensagens pendentes.
- [ ] `GET /internal/v1/jobs/{job_id}` exige autenticação e retorna origem e saídas tipadas.
- [ ] Download exige autenticação e rejeita IDs de saída que não pertençam ao job.
- [ ] Gateway envia as saídas ao chat original e registra cada tentativa/resultado.
- [ ] Estado de entrega não altera o estado do processamento.
- [ ] Testes cobrem imagem, áudio e vídeo, além de falhas de Storage, Redis, API, gateway desconectado e reinicialização durante a entrega.
- [ ] A limitação de entrega *at-least-once* e o risco residual de duplicação estão documentados.

## 10. Fora do escopo imediato

- Implementar o contrato de entrada `POST /internal/v1/media`, já documentado separadamente.
- Garantir que o WhatsApp aceite sticker e áudio como uma única figurinha sonora sincronizada.
- Implementar exatamente-uma-vez no destino WhatsApp sem suporte explícito do protocolo.
- Definir política definitiva de retenção/custos de Storage e Redis além do necessário para recuperação.
- Alterar ou substituir o fluxo de autenticação da sessão Baileys.

Este documento define o contrato pretendido. Os endpoints, eventos e estados descritos aqui só devem ser marcados como implementados depois de alterações no código e validação automatizada correspondentes.
