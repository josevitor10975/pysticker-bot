# Contrato de conclusão Python ↔ Node.js — PySticker Bot

**Status:** proposta v2 — Polling HTTP definido; endpoint de consulta e acompanhamento pelo gateway em implementação.  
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
6. Quando o estado for `completed`, o gateway registra a conclusão e os metadados das saídas retornadas pela API.
7. Quando o estado for `failed`, o gateway registra a falha e encerra o acompanhamento.
8. A entrega dos arquivos ao WhatsApp será uma etapa posterior, usando uma API autenticada de download. O gateway não deve construir caminhos de Storage nem acessar diretamente o Supabase.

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

A entrega de arquivos, o download autenticado das saídas e a idempotência do envio ainda não fazem parte desta implementação.

## 7. Segurança e limites de responsabilidade

### Gateway Node.js + Baileys

- Enviar a mídia e os metadados de origem para a API interna.
- Consultar o job usando o `job_id` retornado pelo POST.
- Continuar consultando até um estado terminal ou até o limite de acompanhamento.
- Registrar o resultado sem acessar Redis, Celery ou Supabase.
- Não inferir caminhos de Storage a partir dos nomes das saídas.

### Backend Python

- Manter o contexto e os caminhos privados das saídas.
- Atualizar os estados do job durante o processamento.
- Autenticar consultas.
- Retornar somente metadados públicos das saídas, sem caminhos privados.
- Responder com erro sanitizado quando Redis estiver indisponível ou o contexto estiver inválido.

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
- [ ] Gateway consulta periodicamente até um estado terminal.
- [ ] Gateway encerra o Polling em `completed`, `failed`, timeout ou desligamento.
- [ ] Testes automatizados cobrem a rota e o cliente HTTP de Polling.
- [ ] A limitação de recuperação após reinicialização do gateway está documentada.

## 10. Fora do escopo imediato

- Implementar o contrato de entrada `POST /internal/v1/media`, já implementado.
- Implementar endpoint de download binário das saídas.
- Enviar automaticamente stickers/áudios pelo Baileys.
- Persistir acompanhamentos ativos e recuperar jobs após reinicialização do gateway.
- Garantir que o WhatsApp aceite sticker e áudio como uma única figurinha sonora sincronizada.
- Implementar entrega exatamente-uma-vez sem suporte explícito do destino.

Este documento define o contrato de acompanhamento por Polling HTTP. Funcionalidades só devem ser marcadas como implementadas depois de alterações no código e validação automatizada correspondentes.
