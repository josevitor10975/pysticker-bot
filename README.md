# PySticker Bot

Bot de WhatsApp desenvolvido em Python para transformar imagens e vídeos em figurinhas WebP. Quando um vídeo contém áudio, o bot pode enviar a faixa de áudio separadamente.

## Comandos

Envie o comando na legenda da imagem/vídeo ou responda diretamente à mensagem de mídia:

- `.make` — cria a figurinha; em vídeos, envia o áudio automaticamente quando existir.
- `.make silent` — cria a figurinha sem enviar o áudio do vídeo.
- `.make sound` — solicita explicitamente o envio do áudio do vídeo.
- `.make clean` — tenta remover o fundo antes de criar uma figurinha de imagem.
- `.help` — mostra a ajuda.

## Processamento de mídia

| Entrada | Processamento | Saída |
|---|---|---|
| Imagem | Pillow, redimensionamento e compressão | WebP estático 512×512, até 100 KB |
| Vídeo | FFmpeg, até 6 segundos e 15 FPS | WebP animado 512×512, até 500 KB |
| Áudio de vídeo | FFmpeg, extração e normalização Opus | OGG/Opus mono enviado separadamente |
| Remoção de fundo | rembg (opcional) | Imagem com transparência |

**Observação:** o áudio não é incorporado à figurinha. A WhatsApp Cloud API envia o sticker visual e o áudio como mensagens separadas.

## Feedback ao usuário

Durante a criação de uma figurinha, o bot informa os principais estados da solicitação:

1. **Recebimento:** confirma que a mídia foi recebida.
2. **Processamento:** informa que a mídia está sendo preparada.
3. **Sucesso:** confirma a conclusão somente depois que a API confirma o envio da figurinha e, quando aplicável, do áudio.
4. **Falha:** informa que não foi possível concluir o processamento.

Erros internos são registrados nos logs e não são expostos nas mensagens enviadas ao usuário.

## Roadmap de desenvolvimento

O desenvolvimento está organizado em três etapas. Os itens são marcados como concluídos somente depois de implementados e validados; a existência de configuração ou estrutura inicial, isoladamente, não significa que uma funcionalidade esteja operacional.

### Etapa 1 — Feedback ao usuário

**Status: Concluída**

- [x] Enviar mensagem de recebimento.
- [x] Informar quando o processamento começar.
- [x] Enviar confirmação de sucesso após a confirmação da API do WhatsApp.
- [x] Informar falhas sem expor detalhes internos.
- [x] Manter os estados de feedback alinhados ao resultado do processamento.

### Etapa 2 — Processamento assíncrono com Redis e Celery

**Status: Em andamento**

O objetivo desta etapa é retirar o processamento pesado do webhook e executá-lo em workers, permitindo que a API responda rapidamente aos eventos recebidos e que solicitações de diferentes usuários sejam processadas de forma independente.

#### 2.1 — Configuração da infraestrutura

- [x] Adicionar Celery com suporte ao Redis nas dependências.
- [x] Disponibilizar configurações de Redis por variáveis de ambiente.
- [x] Criar a aplicação Celery em `app/celery_app.py`.
- [x] Configurar Redis como broker e backend de resultados padrão.
- [x] Documentar a conexão com Redis Cloud e a inicialização do worker.
- [x] Validar a conexão efetiva entre Celery e a instância Redis Cloud.
- [x] Validar a publicação e execução de uma tarefa de diagnóstico por meio do worker, incluindo recuperação do resultado.

#### 2.2 — Tarefas de processamento de mídia

O armazenamento remoto das mídias será feito pelo Supabase Storage. O Redis continuará responsável pela fila e pela coordenação das tarefas; não será utilizado para armazenar arquivos binários.

**Infraestrutura de armazenamento criada:**

- [x] Criar a organização Supabase independente `PySticker Bot`.
- [x] Criar o bucket privado `pysticker-media`.
- [x] Configurar limite de 15 MB por arquivo.
- [x] Restringir os tipos MIME a `image/*` e `video/mp4`.
- [x] Manter o versionamento de objetos desativado.

**Preparação da integração no código:**

- [x] Adicionar `SUPABASE_URL` e `SUPABASE_SECRET_KEY` às configurações da aplicação.
- [x] Documentar as variáveis e seus formatos em `.env.example` e no README.
- [x] Criar testes automatizados para leitura das variáveis e para sua ausência durante a configuração inicial.
- [x] Executar `python -m pytest -q`: 19 testes passaram (1 aviso de depreciação emitido por `fastapi/telemetry` via `opentelemetry._logs`).
- [x] Validar localmente a URL raiz do projeto e uma chave secreta válida no ambiente de desenvolvimento.
- [ ] Configurar e validar `SUPABASE_URL` e `SUPABASE_SECRET_KEY` em cada ambiente de produção/execução (API e worker, quando separados).

**Implementação do Storage:**

- [x] Implementar `app/utils/storage.py` com o SDK oficial `supabase` para upload, download e exclusão no bucket privado.
- [x] Criar testes automatizados com cliente simulado para as operações e validação dos caminhos.
- [x] Executar os testes automatizados no ambiente local: 30 testes passaram (1 aviso de depreciação não bloqueante).
- [x] Executar `python -m scripts.supabase_storage_smoke_test` contra o Supabase real: upload, download, comparação byte a byte, exclusão e confirmação de ausência do objeto aprovados.

**Nota sobre as credenciais:** a URL raiz do projeto e uma chave secreta válida foram confirmadas no ambiente local por meio de operações reais no Storage. A configuração dos demais ambientes de execução (por exemplo, API e worker em produção) continua pendente. Os valores reais nunca devem ser versionados.

**Fluxo de armazenamento planejado:**

1. A API recebe a mídia da WhatsApp Cloud API e envia o arquivo original para `incoming/`.
2. A tarefa Celery recebe apenas o caminho do objeto e os parâmetros necessários, sem transportar bytes pelo Redis.
3. O worker baixa a mídia original, processa o arquivo e gera a figurinha.
4. O worker envia o resultado para `generated/` e, após a confirmação de envio pelo WhatsApp, remove os arquivos temporários.
5. A limpeza também deverá contemplar arquivos abandonados por falhas ou tarefas interrompidas.

Os diretórios `incoming/` e `generated/` são prefixos lógicos dentro do bucket, não diretórios que precisam ser criados manualmente no painel.

**Tarefas de processamento:**

- [ ] Criar tarefas Celery para o fluxo de processamento.
- [ ] Mover o download de mídias para tarefas em background.
- [ ] Executar o processamento de imagens em workers.
- [ ] Executar o processamento de vídeos e a extração de áudio em workers.
- [ ] Enviar a figurinha e o áudio a partir do fluxo assíncrono.
- [ ] Preservar as mensagens de recebimento, processamento, sucesso e falha.

#### 2.3 — Armazenamento temporário no Redis

- [ ] Migrar o mapeamento `PENDING_MEDIA` da memória local para o Redis.
- [ ] Associar respostas e mídias de forma independente por solicitação.
- [ ] Configurar expiração automática das associações temporárias.
- [ ] Garantir que reiniciar a API não apague associações ainda válidas.
- [ ] Isolar os arquivos temporários de cada job para evitar colisões.

#### 2.4 — Desacoplamento do webhook

- [ ] Manter no webhook a validação da requisição e da assinatura.
- [ ] Interpretar e validar os eventos recebidos.
- [ ] Registrar e enfileirar as tarefas necessárias.
- [ ] Remover do ciclo da requisição o download e o processamento pesado.
- [ ] Retornar uma resposta à Meta sem aguardar a conclusão do processamento da mídia.

#### 2.5 — Integração e validação do fluxo assíncrono

- [ ] Integrar webhook, Redis, Celery e workers.
- [ ] Validar o processamento independente de solicitações de múltiplos usuários.
- [ ] Validar o comportamento em reinicializações da API.
- [ ] Testar falhas no download, processamento e envio.
- [ ] Criar testes automatizados para o fluxo assíncrono completo.

**Critérios para concluir a Etapa 2**

- O webhook não executa processamento pesado.
- Solicitações de usuários diferentes são processadas independentemente.
- Reiniciar a API não remove associações de mídia ainda válidas armazenadas no Redis.
- Eventos repetidos não provocam processamento duplicado.
- Falhas temporárias podem ser recuperadas conforme a política de retry.
- O novo fluxo possui cobertura de testes automatizados.

### Etapa 3 — Confiabilidade e operação

**Status: Não iniciada**

- [ ] Implementar persistência e rastreamento do estado dos jobs.
- [ ] Implementar idempotência para eventos recebidos da Meta.
- [ ] Configurar retries com backoff para falhas temporárias.
- [ ] Diferenciar falhas temporárias de erros permanentes que não devem ser repetidos.
- [ ] Definir limites de concorrência e consumo de recursos dos workers.
- [ ] Implementar limpeza automática de arquivos temporários.
- [ ] Definir comportamento de recuperação para tarefas interrompidas.
- [ ] Melhorar logs e mecanismos de monitoramento operacional.

## Infraestrutura assíncrona

A aplicação possui a configuração-base do Celery com Redis:

- Redis Cloud é o serviço Redis escolhido para o ambiente do projeto.
- O Redis é utilizado como broker das tarefas.
- O mesmo endereço Redis é utilizado como backend de resultados por padrão.
- Um backend diferente pode ser definido por `CELERY_RESULT_BACKEND`.
- A aplicação Celery fica em `app/celery_app.py`.
- As configurações são carregadas por variáveis de ambiente em `app/config.py`.

**Estado atual:** a conexão entre Celery e Redis Cloud foi validada com uma tarefa de diagnóstico publicada, executada pelo worker e recuperada pelo backend de resultados. O worker ainda não possui tarefas de negócio de processamento de mídia registradas. O bucket privado e o serviço Python de Storage estão implementados, e as operações reais de upload, download, comparação byte a byte e exclusão foram validadas no Supabase. O webhook continua executando o fluxo de mídia de forma síncrona até a conclusão das próximas partes da Etapa 2.

### Configurar Redis Cloud

Crie uma instância Redis no Redis Cloud e copie a URL de conexão disponibilizada pelo painel. Configure o valor no arquivo local `.env`, mantendo o esquema (`redis://` ou `rediss://`) informado pelo provedor.

Exemplo de formato:

```env
REDIS_URL=redis://default:SUA_SENHA@SEU_ENDPOINT:SUA_PORTA/0
```

Não substitua o valor por uma URL literal no código-fonte e nunca publique o arquivo `.env`. O arquivo `.env.example` contém apenas placeholders.

### Configurar Supabase Storage

No painel do Supabase, abra **Settings → API** e obtenha:

- **Project URL:** URL do projeto, no formato `https://<PROJECT_REF>.supabase.co`.
- **Secret key:** chave secreta do projeto, normalmente com prefixo `sb_secret_`.

Configure os dois valores no arquivo local `.env`:

```env
SUPABASE_URL=https://<PROJECT_REF>.supabase.co
SUPABASE_SECRET_KEY=sb_secret_SUA_CHAVE_SECRETA
```

A chave secreta é exclusiva do backend e possui privilégios elevados. Não use a chave publicável (`sb_publishable_`) para operações administrativas do Storage. Nunca compartilhe a chave secreta, não a inclua no Git e não a imprima em logs.

Em produção, configure as mesmas variáveis no ambiente de cada processo que precisar acessar o Storage. Se API e Celery worker forem serviços separados, ambos devem receber `SUPABASE_URL` e `SUPABASE_SECRET_KEY`. Não é necessário adicionar essas credenciais ao Redis.

O serviço `app/utils/storage.py` usa o SDK oficial `supabase` e mantém as funções de armazenamento local existentes para não interromper o webhook atual. As funções remotas `upload_file`, `download_file` e `delete_file` operam no bucket privado `pysticker-media`. O cliente é criado sob demanda e exige `SUPABASE_URL` e `SUPABASE_SECRET_KEY`; os valores permanecem fora do código-fonte. Os testes automatizados usam um cliente simulado, portanto não substituem a validação real de credenciais e permissões. Para a validação real, o repositório inclui `scripts/supabase_storage_smoke_test.py`: o script envia um PNG de teste para `incoming/_smoke-tests/`, baixa o objeto, compara os bytes e remove o objeto ao final.

### Instalar dependências

```powershell
pip install -r requirements.txt
```

### Iniciar o worker

Com a conexão Redis configurada e o ambiente virtual ativado:

```powershell
celery -A app.celery_app:celery_app worker --loglevel=INFO --pool=solo
```

O parâmetro `--pool=solo` é adequado para desenvolvimento local no Windows. Em ambientes Linux de produção, use o pool padrão prefork, após dimensionar a concorrência conforme CPU e memória disponíveis.

O comando inicia o worker, mas, enquanto as tarefas de negócio não forem implementadas, ele apenas aguarda tarefas registradas na aplicação.

## Requisitos

- Python 3.12+
- Uma instância Redis acessível (Redis Cloud utilizado neste projeto)
- FFmpeg e FFprobe instalados e disponíveis no PATH
- Aplicativo Meta Developer com WhatsApp Cloud API configurada
- URL HTTPS pública para o webhook (ngrok pode ser usado em desenvolvimento)

## Instalação (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Configure no `.env` as credenciais da Meta e as opções do projeto:

- `WHATSAPP_TOKEN`
- `WHATSAPP_PHONE_NUMBER_ID`
- `WHATSAPP_VERIFY_TOKEN`
- `WHATSAPP_APP_SECRET`
- `ENABLE_BACKGROUND_REMOVAL`
- `MAX_VIDEO_SECONDS`
- `REDIS_URL`
- `CELERY_RESULT_BACKEND` (opcional; por padrão utiliza `REDIS_URL`)
- `SUPABASE_URL`
- `SUPABASE_SECRET_KEY` (somente no backend; nunca versionar)

## Executar a API

```powershell
uvicorn app.main:app --reload --port 8000
```

Configure a URL de callback da Meta como `https://SEU-DOMINIO/webhook` e use o mesmo `WHATSAPP_VERIFY_TOKEN` no painel.

## Testes

Testes automatizados (sem acessar serviços externos):

```powershell
pytest -q
```

Teste real do Supabase Storage (requer `SUPABASE_URL` e `SUPABASE_SECRET_KEY` configuradas no `.env`):

```powershell
python -m scripts.supabase_storage_smoke_test
```

O smoke test faz upload de um PNG pequeno, baixa o mesmo objeto, compara o conteúdo e tenta removê-lo ao final. Ele não imprime nem solicita as credenciais.

## Estrutura do projeto

```
app/
├── api/whatsapp_webhook.py
├── celery_app.py
├── commands/parser.py
├── config.py
├── integrations/whatsapp.py
├── services/
│   ├── audio_processor.py
│   ├── background_remover.py
│   ├── image_processor.py
│   ├── media_pipeline.py
│   └── video_processor.py
└── utils/storage.py
tests/
```

## Limitações e segurança

- A associação entre uma resposta e a mídia original ainda usa cache em memória com expiração. Reiniciar o processo limpa esse cache.
- O webhook ainda processa a mídia durante a requisição. A migração para tarefas Celery está planejada na Etapa 2.
- O worker Celery ainda não possui tarefas de negócio de processamento de mídia registradas.
- O serviço Python possui operações de Storage validadas contra o projeto Supabase real no ambiente local; a configuração dos ambientes de produção e a integração ao fluxo assíncrono ainda estão pendentes.
- A integração deverá definir política de expiração e limpeza automática para objetos temporários no Supabase Storage.
- A pasta local `storage/` continua sendo utilizada pelo fluxo síncrono atual até a migração para o armazenamento remoto.
- Configure `WHATSAPP_APP_SECRET`; a validação de assinatura é permissiva quando essa variável está vazia, apenas para facilitar testes locais.
- Adicione monitoramento, rate limiting, retries e limites adequados antes de expor o serviço publicamente.
- `.make clean` depende do pacote `rembg` e pode exigir recursos adicionais na primeira execução.

Não publique seu arquivo `.env` nem compartilhe tokens de acesso.
