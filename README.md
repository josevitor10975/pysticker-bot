# PySticker Bot

MVP em Python para receber imagens e áudios pelo WhatsApp, gerar stickers WebP e devolver mídia ao usuário.

## Estado do MVP

- [x] Webhook FastAPI (verificação GET e recebimento POST)
- [x] Download de mídia pela WhatsApp Cloud API
- [x] Conversão de imagem para WebP 512x512, limite de 100 KB
- [x] Remoção opcional de fundo via legenda `sem fundo`
- [x] Normalização de áudio para OGG/Opus mono, até 10 segundos
- [x] Envio de figurinha estática e áudio separado
- [ ] Figurinhas animadas
- [ ] Associação de áudio à figurinha via API de terceiros
- [ ] Persistência de sessões e fila de processamento
- [ ] Limpeza automática de arquivos temporários

## Requisitos

- Python 3.12+
- FFmpeg instalado e disponível no PATH
- Conta Meta Developer, app com WhatsApp Cloud API e número de teste/produção
- URL HTTPS pública para o webhook (ngrok serve para desenvolvimento)

## Instalação (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Preencha `.env` com o token temporário/permanente, Phone Number ID, Verify Token e App Secret da Meta.

## Executar localmente

```powershell
uvicorn app.main:app --reload --port 8000
```

Configure a URL de callback da Meta como `https://SEU-DOMINIO/webhook` e use o mesmo `WHATSAPP_VERIFY_TOKEN` no painel.

## Comportamento

1. Envie `oi` para receber instruções.
2. Envie uma imagem para gerar e receber uma figurinha.
3. Envie uma imagem com a legenda `sem fundo` para tentar remover o fundo antes da conversão.
4. Envie um áudio para receber uma versão normalizada separadamente.

## Testes

```powershell
pytest -q
```

## Limitações e segurança

- A integração com stickers sonoros não está disponível na API pública de stickers de terceiros no momento. O MVP envia o sticker visual e o áudio separadamente.
- Este starter não implementa fila. Em produção, mova o processamento para um worker e responda ao webhook rapidamente.
- Configure `WHATSAPP_APP_SECRET` para validar a assinatura dos webhooks. A validação é permissiva apenas quando a variável está vazia, para facilitar o primeiro teste local; não deixe vazia em produção.
- Aplique limites de tamanho, autenticação, rate limiting e política de retenção antes de expor publicamente.
- Os arquivos recebidos ficam em `storage/`; implemente expiração/limpeza antes de operar com usuários reais.
- Não publique seu `.env` nem compartilhe tokens.
