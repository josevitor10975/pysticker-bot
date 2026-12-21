# Deploy em VPS

Esta configuração prepara o PySticker Bot para execução em uma VPS Linux com Docker Compose. O CI publica as imagens no GHCR; o deploy no servidor ainda é iniciado manualmente.

## Arquitetura de produção

- **API:** FastAPI na imagem Python.
- **Worker:** Celery na mesma imagem Python, com concorrência inicial limitada a 1.
- **Gateway:** Node.js + Baileys, em container separado.
- **Redis:** serviço externo configurado por `REDIS_URL` (por exemplo, Redis Cloud).
- **Supabase Storage:** continua externo para armazenar mídias e resultados.

A API não publica uma porta diretamente no host. O Gateway acessa a API pela rede interna do Compose. O Redis também não é iniciado pelo Compose: API e worker usam o mesmo Redis externo por `REDIS_URL`.

## Imagens GHCR

Em cada push na `master`, depois que os testes Python e Node.js passarem, o job de containers constrói as imagens e publica:

- `ghcr.io/josevitor10975/pysticker-python:latest`
- `ghcr.io/josevitor10975/pysticker-python:sha-<commit>`
- `ghcr.io/josevitor10975/pysticker-gateway:latest`
- `ghcr.io/josevitor10975/pysticker-gateway:sha-<commit>`

Pull Requests executam testes e builds, mas não publicam imagens. A autenticação usa o `GITHUB_TOKEN` do Actions, com permissão `packages: write`; não é necessário criar um PAT para o workflow.

## Preparação da VPS

1. Instale Docker Engine e o plugin Docker Compose em uma VPS Linux.
2. Clone o repositório em um diretório de operação, por exemplo `/opt/pysticker-bot`.
3. Crie `.env.production` no servidor. Use `.env.example` e `gateway/.env.example` como referência, reunindo no arquivo de produção as variáveis necessárias para API, worker e Gateway.
4. Configure os valores reais de `INTERNAL_API_TOKEN`, `REDIS_URL`, `SUPABASE_URL` e `SUPABASE_SECRET_KEY`. O mesmo `INTERNAL_API_TOKEN` deve ser usado pelo backend e pelo Gateway.
5. Configure `AUTHORIZED_GROUPS` com os JIDs dos grupos permitidos. Lista vazia mantém a política default-deny.
6. Nunca versione nem compartilhe `.env.production`. Mantenha `ENABLE_DEV_ROUTES=false`.

O Compose atual usa `.env.production` como arquivo de ambiente para os três serviços. O Gateway recebe `PYTHON_API_URL=http://api:8000` e `BAILEYS_AUTH_DIR=/app/.auth` por configuração do Compose.

Se os pacotes GHCR forem privados, autentique a VPS no GHCR antes do pull com um token de leitura de pacotes. Não armazene esse token no repositório.

## Primeiro deploy

Valide a configuração:

```bash
docker compose -f compose.production.yml config
```

Baixe e inicie os serviços:

```bash
docker compose -f compose.production.yml pull
docker compose -f compose.production.yml up -d
```

Verifique o estado:

```bash
docker compose -f compose.production.yml ps
docker compose -f compose.production.yml logs --tail=100 api worker gateway
```

## Pareamento do WhatsApp

Depois que o Gateway estiver iniciado, acompanhe os logs por uma sessão SSH confiável:

```bash
docker compose -f compose.production.yml logs -f gateway
```

Faça o pareamento pelo QR Code com o número dedicado ao bot. O diretório `/app/.auth` é montado no volume nomeado `baileys_auth`; recriar ou atualizar o container não deve apagar a sessão. Não remova esse volume durante atualizações. O QR Code e os arquivos de autenticação são sensíveis e não devem ser compartilhados.

## Atualização de versão

O workflow publica tags imutáveis `sha-<commit>` e a tag móvel `latest`. Para selecionar uma versão específica, configure as variáveis de imagem no arquivo `.env` usado pelo Compose (não no `.env.production` de runtime):

```env
PYSTICKER_PYTHON_IMAGE=ghcr.io/josevitor10975/pysticker-python:sha-<commit>
PYSTICKER_GATEWAY_IMAGE=ghcr.io/josevitor10975/pysticker-gateway:sha-<commit>
```

Depois execute:

```bash
docker compose -f compose.production.yml pull
docker compose -f compose.production.yml up -d
```

Para voltar a acompanhar a versão mais recente da `master`, use as imagens com tag `latest`. Em produção, prefira fixar as duas imagens no mesmo commit para manter API/worker e Gateway alinhados.

## Persistência e segurança

- `baileys_auth`: credenciais privadas da sessão WhatsApp; preserve e faça backup com acesso restrito.
- `rembg_models`: modelos baixados pelo processamento de remoção de fundo.
- Segredos ficam apenas nos arquivos de ambiente do servidor, nunca nas imagens ou no Git.
- A API não é publicada diretamente na internet pelo Compose.
- O QR Code deve ser acessado somente por uma sessão administrativa confiável.

## Limites desta etapa

O workflow automatiza CI e publicação no GHCR. O deploy ainda é iniciado manualmente na VPS. Automação por SSH, health check pós-atualização, rollback automático e estratégia de backup/restore serão etapas posteriores. As imagens atuais são construídas para a arquitetura padrão `linux/amd64`; suporte ARM64 não está declarado.
