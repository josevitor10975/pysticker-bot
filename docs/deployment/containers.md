# Preparação de containers para produção

Esta configuração prepara o PySticker Bot para execução em uma VPS Linux com Docker Compose. O CI já publica as imagens no GHCR após os testes passarem; deploy automatizado na VPS ainda não está implementado.

## Serviços

- `api`: FastAPI, porta 8000 disponível somente na rede interna do Compose.
- `worker`: Celery usando a mesma imagem Python da API, com concorrência inicial limitada a um processo.
- `gateway`: Node.js + Baileys, responsável pela sessão WhatsApp.

Redis Cloud e Supabase Storage continuam como serviços externos. Não há Redis local neste Compose de produção.

## Arquivos

- `Dockerfile`: imagem compartilhada pela API e pelo worker.
- `gateway/Dockerfile`: imagem independente do Gateway.
- `compose.production.yml`: orquestração de produção.
- `.env.production.example`: modelo de variáveis para a VPS.

## Preparação na VPS

1. Copie `.env.production.example` para `.env.production`.
2. Preencha Redis, Supabase, `INTERNAL_API_TOKEN` e `AUTHORIZED_GROUPS`.
3. Mantenha `ENABLE_DEV_ROUTES=false` e não exponha a porta da API publicamente.
4. Preserve o volume `baileys_auth` entre recriações do Gateway; ele contém a sessão privada do WhatsApp.
5. Preserve `rembg_models` para evitar baixar novamente os modelos de remoção de fundo.

Use o arquivo de ambiente também para a interpolação das imagens no Compose:

```bash
docker compose --env-file .env.production -f compose.production.yml config
docker compose --env-file .env.production -f compose.production.yml pull
docker compose --env-file .env.production -f compose.production.yml up -d
```

O parâmetro `--env-file` é necessário para que o Compose leia `PYSTICKER_PYTHON_IMAGE` e `PYSTICKER_GATEWAY_IMAGE` ao resolver as referências de imagem. O `env_file` dos serviços tem outra finalidade: disponibilizar as variáveis dentro dos containers.

## CI e publicação GHCR

O workflow `.github/workflows/ci.yml` executa testes Python e Node.js e, após ambos passarem, constrói as duas imagens. Em pushes na `master`, publica no GHCR tags `latest` e `sha-<commit>`. Pull Requests validam testes e builds, mas não publicam imagens.

A publicação não acessa a VPS e não configura CD. O arquivo `docker-compose.yml` permanece dedicado ao Redis de desenvolvimento; ele não é utilizado pelo Compose de produção.

Consulte [../deployment.md](../deployment.md) para o procedimento completo de implantação, pareamento e atualização.
