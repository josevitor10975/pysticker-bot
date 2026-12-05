# PySticker Bot

Bot de WhatsApp em Python para transformar imagens e vídeos em figurinhas WebP. Quando um vídeo contém áudio, o bot pode enviar a faixa de áudio separadamente.

## Comandos

Envie o comando na legenda da imagem/vídeo ou responda diretamente à mensagem de mídia:

- `.make` — cria a figurinha; em vídeos, envia o áudio automaticamente quando existir.
- `.make silent` — cria a figurinha sem enviar o áudio do vídeo.
- `.make sound` — solicita explicitamente o envio do áudio do vídeo.
- `.make clean` — tenta remover o fundo antes de criar uma figurinha de imagem.
- `.help` — mostra a ajuda.

## Processamento

| Entrada | Processamento | Saída |
|---|---|---|
| Imagem | Pillow, redimensionamento e compressão | WebP estático 512×512, até 100 KB |
| Vídeo | FFmpeg, até 6 segundos e 15 FPS | WebP animado 512×512, até 500 KB |
| Áudio de vídeo | FFmpeg, extração e normalização Opus | OGG/Opus mono enviado separadamente |
| Remoção de fundo | rembg (opcional) | Imagem com transparência |

**Observação:** o áudio não é incorporado à figurinha. A WhatsApp Cloud API envia o sticker visual e o áudio como mensagens separadas.

## Feedback de processamento

Ao executar um comando de criação, o bot envia mensagens de recebimento e início do processamento. Ao final, informa se a figurinha foi enviada ou se ocorreu uma falha. Erros internos são registrados no log e não são expostos nas mensagens ao usuário. O aviso de sucesso só é enviado depois que a API confirma o envio da figurinha (e do áudio, quando aplicável).

## Infraestrutura assíncrona (Etapa 2)

A aplicação inclui a configuração-base do Celery com Redis:

- Redis Cloud é utilizado como broker das tarefas.
- O mesmo endereço Redis é utilizado como backend de resultados por padrão.
- Um backend diferente pode ser definido por `CELERY_RESULT_BACKEND`.
- A aplicação Celery fica em `app/celery_app.py`.
- As configurações são carregadas de variáveis de ambiente pelo `app/config.py`.

### Configurar Redis Cloud

Crie uma instância Redis no Redis Cloud e copie a URL de conexão disponibilizada pelo painel. Configure o valor no arquivo local `.env`, mantendo o esquema (`redis://` ou `rediss://`) informado pelo provedor.

Exemplo de formato:

```env
REDIS_URL=redis://default:SUA_SENHA@SEU_ENDPOINT:SUA_PORTA/0
```

Não substitua o valor por uma URL literal no código-fonte e nunca publique o arquivo `.env`. O arquivo `.env.example` contém apenas placeholders.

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

**Escopo desta parte:** esta entrega configura Redis e Celery, mas ainda não move o processamento do webhook para tarefas. O worker inicia e aguarda tarefas; nenhuma tarefa de mídia foi registrada nesta etapa. O webhook permanece síncrono até as próximas partes da Etapa 2.

## Requisitos

- Python 3.12+
- Uma instância Redis acessível (Redis Cloud recomendado para este projeto)
- FFmpeg e FFprobe instalados e disponíveis no PATH
- Aplicativo Meta Developer com WhatsApp Cloud API configurada
- URL HTTPS pública para o webhook (ngrok pode ser usado em desenvolvimento)

## Instalação (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Configure no `.env` as credenciais da Meta e a URL do Redis:

- `WHATSAPP_TOKEN`
- `WHATSAPP_PHONE_NUMBER_ID`
- `WHATSAPP_VERIFY_TOKEN`
- `WHATSAPP_APP_SECRET`
- `ENABLE_BACKGROUND_REMOVAL`
- `MAX_VIDEO_SECONDS`
- `REDIS_URL`
- `CELERY_RESULT_BACKEND` (opcional; por padrão utiliza `REDIS_URL`)

## Executar a API

```powershell
uvicorn app.main:app --reload --port 8000
```

Configure a URL de callback da Meta como `https://SEU-DOMINIO/webhook` e use o mesmo `WHATSAPP_VERIFY_TOKEN` no painel.

## Testes

```powershell
pytest -q
```

## Estrutura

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

- A associação entre uma resposta e a mídia original usa cache em memória com expiração. Reiniciar o processo limpa esse cache.
- O webhook ainda processa a mídia durante a requisição. A migração para tarefas Celery está planejada para as próximas partes da Etapa 2.
- O worker Celery ainda não possui tarefas de negócio registradas nesta etapa.
- Arquivos em `storage/` precisam de política de expiração e limpeza automática.
- Configure `WHATSAPP_APP_SECRET`; a validação de assinatura é permissiva quando essa variável está vazia, apenas para facilitar testes locais.
- Adicione monitoramento, rate limiting, retries e limites adequados antes de expor o serviço publicamente.
- `.make clean` depende do pacote `rembg` e pode exigir recursos adicionais na primeira execução.

Não publique seu `.env` nem compartilhe tokens de acesso.
