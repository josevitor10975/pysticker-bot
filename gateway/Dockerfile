FROM node:22-bookworm-slim

ENV NODE_ENV=production \
    BAILEYS_AUTH_DIR=/app/.auth

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts --no-audit --no-fund \
    && npm cache clean --force

COPY --chown=node:node src ./src

RUN mkdir -p /app/.auth \
    && chown -R node:node /app

USER node

CMD ["npm", "start"]
