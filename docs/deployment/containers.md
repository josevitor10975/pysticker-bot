# Preparação de containers para produção

Esta configuração prepara o PySticker Bot para execução em uma VPS Linux. Ela não realiza deploy nem publica imagens no GHCR.

## Serviços

- \`api\`: FastAPI, porta 8000 disponível somente na rede interna do Compose.
- \`worker\`: Celery usando a mesma imagem Python da API, com concorrência inicial limitada a um processo.
- \`gateway\`: Node.js + Baileys, responsável pela sessão WhatsApp.

Redis Cloud e Supabase Storage continuam sendo serviços externos. Não há Redis local neste Compose de produção.

## Arquivos

- \`Dockerfile\`: imagem compartilhada pela API e pelo Worker.
- \`gateway/Dockerfile\`: imagem independente do Gateway.
- \`compose.production.yml\`: orquestração de produção, separada do Compose de desenvolvimento.
- \`.env.production.example\`: modelo de variáveis para a VPS.

## Preparação na VPS

1. Copie \`.env.production.example\` para \`.env.production\`.
2. Preencha Redis, Supabase, \`INTERNAL_API_TOKEN\` e \`AUTHORIZED_GROUPS\`.
3. Mantenha \`ENABLE_DEV_ROUTES=false\` e não exponha a porta da API publicamente.
4. Garanta que o volume \`baileys_auth\` seja preservado entre recriações do Gateway. Ele contém a sessão privada do WhatsApp.
5. Preserve também \`rembg_models\` para evitar baixar novamente os modelos de remoção de fundo.

Quando as imagens estiverem publicadas no GHCR, a VPS poderá autenticar no registry, executar \`docker compose --env-file .env.production -f compose.production.yml pull\` e então \`up -d\`.

## CI atual

O workflow constrói as duas imagens para validar os Dockerfiles, depois dos testes Python e Node.js. Nesta etapa, ele não publica imagens, não acessa VPS e não faz deploy. A publicação no GHCR e o deploy por SSH serão etapas posteriores.

O arquivo \`docker-compose.yml\` existente permanece dedicado ao Redis de desenvolvimento e não é alterado por esta preparação.
