# Contrato de correlação de jobs no Redis

**Status:** proposta original supersedida pela implementação atual. Consulte a seção “Implementação validada” ao final; as seções seguintes registram a decisão arquitetural inicial e não devem ser usadas como checklist de tarefas pendentes.  
**Etapa:** Etapa 2 — persistência das associações temporárias.  
**Escopo:** persistir o contexto de origem de cada job criado pelo backend Python, permitindo recuperar a conversa correta após o processamento assíncrono.

## 1. Contexto atual

O projeto já utiliza a mesma instância Redis Cloud como broker e backend de resultados do Celery, configurada por `REDIS_URL` e, opcionalmente, `CELERY_RESULT_BACKEND`.

O endpoint `POST /internal/v1/media` recebe `chat_id`, `sender_id` e `message_id`; o serviço `enqueue_media` persiste esses identificadores no contexto associado ao `job_id` antes de publicar a tarefa Celery.

O fluxo legado da WhatsApp Cloud API e o armazenamento `pending-media` são mecanismos distintos do contexto de um job já enfileirado. O armazenamento de mídia pendente foi migrado para Redis; não confundir sua expiração de 600 segundos com o TTL do contexto de jobs.

## 2. Objetivo e responsabilidades

O Redis armazenará somente metadados pequenos de correlação. Arquivos binários continuam exclusivamente no Supabase Storage; tarefas e resultados internos continuam sob responsabilidade do Celery.

- **FastAPI:** gera o `job_id`, valida a requisição, grava o contexto e publica a tarefa.
- **Celery:** processa a mídia e mantém seu fluxo atual.
- **Futuro componente de conclusão em Python:** recuperará o contexto pelo `job_id` e o utilizará para encaminhar o resultado ao gateway.
- **Gateway Node.js + Baileys:** não acessará Redis diretamente. A comunicação com Python permanece mediada por contratos HTTP, preservando o encapsulamento da infraestrutura.

## 3. Chave Redis

Formato versionado e com namespace próprio:

```text
pysticker:job-context:v1:<job_id>
```

Exemplo ilustrativo:

```text
pysticker:job-context:v1:3f9d6a2a0f0a4f8ba55389db5303c51e
```

O prefixo `pysticker:` evita colisões com chaves internas do Celery e com outras aplicações que eventualmente compartilhem a instância. A versão `v1` permite evoluir o formato sem interpretar registros antigos com um schema novo.

## 4. Formato do valor

Armazenar um documento JSON usando Redis `SET` com expiração:

```json
{
  "schema_version": 1,
  "job_id": "3f9d6a2a0f0a4f8ba55389db5303c51e",
  "chat_id": "120363000000000000@g.us",
  "sender_id": "5511999999999",
  "message_id": "wamid.example-message-id",
  "media_type": "audio",
  "command": ".make",
  "status": "queued",
  "created_at": "2026-12-15T18:30:00Z"
}
```

Regras:

- `job_id` é gerado exclusivamente pelo backend Python.
- `chat_id`, `sender_id` e `message_id` são strings opacas recebidas do gateway; não devem ser parseadas nem normalizadas.
- `media_type` e `command` são os valores já validados pelo backend.
- `status` começa como `queued`; estados posteriores só serão adicionados quando houver um fluxo de atualização de status definido.
- `created_at` deve ser UTC em ISO 8601.
- Não armazenar arquivo, Base64, token de autenticação, credencial ou URL assinada do Storage.
- Não armazenar dados de perfil ou conteúdo da conversa que não sejam necessários para responder à mensagem de origem.

## 5. Expiração (TTL)

**Valor configurado no projeto: 86.400 segundos (24 horas).**

O TTL deve ser configurável por variável de ambiente:

```env
JOB_CONTEXT_TTL_SECONDS=86400
```

A expiração limita a retenção de identificadores de conversa e impede o acúmulo indefinido de registros. O valor de 24 horas é uma decisão inicial de desenvolvimento, não uma garantia de que todos os jobs terão esse prazo operacional; deverá ser revisto quando retries, filas demoradas e política de entrega estiverem implementados.

A gravação deve definir o TTL na mesma operação Redis (`SET ... EX`) para evitar a criação de chaves sem expiração caso o processo falhe entre duas operações.

## 6. Ordem das operações

A gravação do contexto deve ocorrer depois do upload do original ao Storage e antes da publicação da tarefa Celery:

1. Validar arquivo, MIME type, extensão, tamanho, comando e metadados.
2. Gerar `job_id` e `media_id`.
3. Enviar o original para `incoming/<job_id>/` no Supabase Storage.
4. Gravar `pysticker:job-context:v1:<job_id>` no Redis, já com TTL.
5. Publicar a tarefa Celery com os argumentos atuais.
6. Retornar HTTP 202 e o `job_id`.

Essa ordem evita publicar uma tarefa antes de existir contexto para correlacioná-la. Se a gravação Redis ou a publicação Celery falhar, a entrada deve falhar de forma controlada: remover a chave de contexto, quando criada, e executar a limpeza do objeto enviado, seguindo o padrão de compensação já utilizado pelo serviço de intake. Não retornar HTTP 202 se a associação não tiver sido persistida.

A implementação deve manter a lógica de upload e enfileiramento centralizada em `app/services/media_intake.py`, sem duplicá-la no endpoint HTTP.

## 7. Leitura e ausência de contexto

A leitura futura será feita pelo backend Python usando o `job_id`:

- Chave encontrada: desserializar e validar `schema_version` e campos obrigatórios.
- Chave inexistente/expirada: tratar como contexto indisponível; não tentar adivinhar o chat de destino.
- JSON inválido ou versão desconhecida: registrar erro operacional sem expor os dados pessoais nos logs.
- Após a entrega final confirmada, a remoção antecipada poderá ser feita pelo backend. A retenção e a remoção só devem ser implementadas quando o contrato de conclusão estiver definido.

O gateway não deve consultar essa chave. Um contrato HTTP separado deverá transportar a conclusão do job e o contexto necessário ao envio, ou o backend poderá iniciar uma chamada autenticada ao gateway. Essa decisão pertence à etapa de callback/entrega e não deve ser antecipada neste contrato.

## 8. Isolamento e configuração Redis

A implementação reutilizará a conexão Redis já configurada pelo projeto. Não criar outra instância nem alterar manualmente o banco no Redis Cloud nesta etapa.

- Criar um cliente Redis da aplicação a partir de `settings.redis_url`, separado da configuração interna do Celery.
- Utilizar `decode_responses=True` para facilitar a leitura de strings/JSON.
- Manter todas as chaves da aplicação sob o prefixo `pysticker:`.
- Não executar `FLUSHDB`, `FLUSHALL` ou operações de limpeza globais.
- Não registrar `REDIS_URL`, senha, tokens ou o JSON completo de contexto nos logs.
- Tratar indisponibilidade Redis como falha de intake; sem persistência do contexto, não aceitar o job.

## 9. Configuração proposta

O modelo de configuração já inclui:

| Variável | Padrão | Finalidade |
| --- | --- | --- |
| `JOB_CONTEXT_TTL_SECONDS` | `86400` | Expiração do contexto de correlação. |

A variável está documentada em `.env.example` e `.env.production.example`; o segredo Redis permanece em `REDIS_URL`. Nenhuma credencial deve ser adicionada ao repositório.

## 10. Testes necessários

- [ ] Gravar contexto JSON com todos os campos esperados.
- [ ] Confirmar que a chave usa o namespace e o `job_id` corretos.
- [ ] Confirmar que a chave recebe TTL configurado.
- [ ] Recuperar e desserializar o contexto corretamente.
- [ ] Tratar chave inexistente ou expirada.
- [ ] Tratar falha de conexão Redis sem publicar tarefa Celery.
- [ ] Tratar falha de publicação Celery removendo contexto e objeto de entrada quando possível.
- [ ] Garantir que os bytes da mídia não são armazenados no Redis.
- [ ] Garantir que as chaves internas do Celery não são afetadas.
- [ ] Executar a suíte completa de regressão para preservar o comportamento existente.

Os testes unitários devem usar Redis simulado/fakeredis ou mocks, sem depender de Redis Cloud. Uma validação de integração separada poderá usar a instância real depois que a implementação estiver aprovada.

## 11. Fora do escopo

- Migrar o cache legado `PENDING_MEDIA` do webhook para Redis.
- Implementar Node.js ou Baileys.
- Implementar callback de conclusão ou envio de mídia ao WhatsApp.
- Implementar idempotência, retries, recuperação de jobs ou limpeza automática de arquivos.
- Alterar broker, backend de resultados, database index ou plano do Redis Cloud.

Esses itens permanecem em suas respectivas etapas do roadmap.

## 12. Critério de conclusão

Este contrato será considerado implementado somente quando o contexto for gravado antes do enfileiramento, recuperável pelo `job_id`, protegido por TTL, coberto por testes de falha e sem regressão nos fluxos atuais de mídia e Celery.


## Implementação validada

A proposta deste documento foi implementada e integrada ao fluxo atual:

- O armazenamento é feito em `app/services/job_context_store.py`, usando a chave `pysticker:job-context:v1:{job_id}`.
- `save_job_context` grava `schema_version`, `job_id`, identificadores de origem, tipo de mídia, comando, status inicial e data UTC.
- A gravação usa `SET` com expiração na mesma operação Redis, conforme `JOB_CONTEXT_TTL_SECONDS` (padrão de 86.400 segundos).
- `app/services/media_intake.py` persiste o contexto depois do upload da mídia e antes de publicar a tarefa Celery. Em falha de enfileiramento, tenta remover o contexto e os objetos de entrada.
- O estado do job é atualizado para `queued`, `processing`, `completed` ou `failed`, incluindo metadados das saídas quando disponíveis, sem renovar intencionalmente o TTL original.
- As rotas internas autenticadas em `app/api/internal.py` permitem consultar o job e baixar somente saídas registradas de jobs concluídos. O Gateway não acessa Redis diretamente.
- O contrato de conclusão e o Gateway usam Polling HTTP; recuperação dos acompanhamentos após reinicialização do Gateway permanece pendente.

### O que ainda precisa ser validado

- [ ] Recuperação de jobs acompanhados após reinicialização do Gateway.
- [ ] Cenários de falha/concorrência entre gravação de contexto, publicação Celery e atualização do estado.
- [ ] Expiração real do contexto após o TTL completo e comportamento do Gateway diante de contexto expirado.
- [ ] Garantir por teste de integração que falhas de persistência Redis não publicam tarefas e que a compensação remove objetos quando possível.

Os checklists das seções originais descrevem a proposta anterior e devem ser lidos como histórico, não como o estado atual. Para o contrato HTTP entre os serviços, consulte [node-python-contract.md](./node-python-contract.md) e [node-python-completion-contract.md](./node-python-completion-contract.md).
