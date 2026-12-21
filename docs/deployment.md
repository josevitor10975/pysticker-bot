# Deploy em VPS

Esta configuração prepara o PySticker Bot para execução em uma VPS Linux com Docker Compose. O CI publica as imagens no GHCR; o deploy no servidor ainda é iniciado manualmente.

## Arquitetura de produção

- **API:** FastAPI na imagem Python.
- **Worker:** Celery na mesma imagem Python, com concorrência inicial limitada a 1.
- **Gateway:** Node.js + Baileys, em container separado.
- **Redis:** serviço externo configurado por `REDIS_URL` (por exemplo, Redis Cloud).
- **Supabase Storage:** continua externo para armazenar mídias e resultados.

A API não publica uma porta diretamente no host. O Gateway acessa a API pela rede interna do Compose. O Redis não é iniciado pelo Compose: API e worker usam a instância externa indicada em `REDIS_URL`.

## Imagens GHCR

Em pushes na `master`, depois que os testes Python e Node.js passam, o job de containers constrói e publica:

- `ghcr.io/josevitor10975/pysticker-python:latest`
- `ghcr.io/josevitor10975/pysticker-python:sha-<commit>`
- `ghcr.io/josevitor10975/pysticker-gateway:latest`
- `ghcr.io/josevitor10975/pysticker-gateway:sha-<commit>`

Pull Requests executam testes e builds, mas não publicam imagens. A autenticação do workflow usa `GITHUB_TOKEN` com permissão `packages: write`; não é necessário PAT para publicar.

## Preparação da VPS

1. Instale Docker Engine e o plugin Docker Compose em uma VPS Linux.
2. Clone o repositório em um diretório de operação, por exemplo `/opt/pysticker-bot`.
3. Copie o modelo de produção: `cp .env.production.example .env.production`.
4. Preencha os valores reais de `INTERNAL_API_TOKEN`, `REDIS_URL`, `SUPABASE_URL` e `SUPABASE_SECRET_KEY`.
5. Configure `AUTHORIZED_GROUPS` com os JIDs dos grupos permitidos. Lista vazia mantém a política default-deny.
6. Mantenha `ENABLE_DEV_ROUTES=false`. Nunca versione nem compartilhe `.env.production`.

O mesmo arquivo `.env.production` é carregado nos três serviços pelo Compose. Ele também contém as variáveis `PYSTICKER_PYTHON_IMAGE` e `PYSTICKER_GATEWAY_IMAGE`, usadas na interpolação das imagens. O Gateway recebe `PYTHON_API_URL=http://api:8000` e `BAILEYS_AUTH_DIR=/app/.auth` pelo Compose. O mesmo `INTERNAL_API_TOKEN` é utilizado pelo Gateway e pela API.

Se os pacotes GHCR estiverem privados, autentique a VPS no registry antes do pull usando um token com permissão de leitura de pacotes. Não armazene esse token no repositório nem em imagens.

## Primeiro deploy

Use `--env-file .env.production` em todos os comandos. O `env_file` declarado dentro dos serviços injeta variáveis nos containers, mas não substitui o arquivo usado pelo Compose para interpolar `${PYSTICKER_PYTHON_IMAGE}` e `${PYSTICKER_GATEWAY_IMAGE}`.

Valide a configuração:

```bash
docker compose --env-file .env.production -f compose.production.yml config
```

Baixe e inicie os serviços:

```bash
docker compose --env-file .env.production -f compose.production.yml pull
docker compose --env-file .env.production -f compose.production.yml up -d
```

Verifique o estado:

```bash
docker compose --env-file .env.production -f compose.production.yml ps
docker compose --env-file .env.production -f compose.production.yml logs --tail=100 api worker gateway
```

## Pareamento do WhatsApp

Depois que o Gateway estiver iniciado, acompanhe os logs por uma sessão SSH confiável:

```bash
docker compose --env-file .env.production -f compose.production.yml logs -f gateway
```

Faça o pareamento pelo QR Code com o número dedicado ao bot. O diretório `/app/.auth` é montado no volume nomeado `baileys_auth`; recriar ou atualizar o container não deve apagar a sessão. Não remova esse volume durante atualizações. QR Code e arquivos de autenticação são sensíveis e não devem ser compartilhados. Acompanhe o QR somente por sessão administrativa confiável.

## Atualização e seleção de versão

O workflow publica tags imutáveis `sha-<commit>` e a tag móvel `latest`. Para selecionar uma versão específica, edite as variáveis de imagem em `.env.production`:

```env
PYSTICKER_PYTHON_IMAGE=ghcr.io/josevitor10975/pysticker-python:sha-<commit>
PYSTICKER_GATEWAY_IMAGE=ghcr.io/josevitor10975/pysticker-gateway:sha-<commit>
```

Depois execute:

```bash
docker compose --env-file .env.production -f compose.production.yml pull
docker compose --env-file .env.production -f compose.production.yml up -d
```

Para acompanhar a versão mais recente publicada da `master`, use a tag `latest`. Em produção, prefira fixar as duas imagens no mesmo commit para manter API/worker e Gateway alinhados. Registre as tags anteriores antes de atualizar; rollback ainda é manual: restaure as tags anteriores no arquivo e repita `pull` e `up -d`.

## Persistência e segurança

- `baileys_auth`: credenciais privadas da sessão WhatsApp; preserve e faça backup com acesso restrito.
- `rembg_models`: modelos baixados pelo processamento de remoção de fundo.
- Redis e Supabase permanecem externos; backups e disponibilidade desses serviços seguem as políticas dos respectivos provedores.
- Segredos ficam apenas no arquivo de ambiente do servidor, nunca nas imagens ou no Git.
- A API não é publicada diretamente na internet pelo Compose.
- Não use `docker compose down -v`: a opção remove volumes nomeados e pode apagar a sessão Baileys e os modelos baixados.

## Limites desta etapa

O workflow automatiza CI e publicação no GHCR. O deploy ainda é iniciado manualmente na VPS. Automação por SSH, health check pós-atualização, rollback automático e procedimento de backup/restore testado permanecem pendentes. As imagens atuais são construídas para a arquitetura padrão `linux/amd64`; suporte ARM64 não está declarado.
