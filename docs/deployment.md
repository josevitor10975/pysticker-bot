# Deploy e operação em VPS

Este documento descreve a arquitetura de produção implantada inicialmente, o processo de atualização e o estado de recuperação da infraestrutura.

> **Estado em 28/12/2026:** o PySticker Bot já foi implantado em uma VPS Hostinger KVM 2 usando Docker, Docker Compose e Dokploy. Essa VPS foi colocada offline preventivamente após um incidente de segurança envolvendo um processo suspeito identificado pelo monitoramento da Hostinger. A implantação histórica foi real, mas o serviço não deve ser considerado disponível enquanto a infraestrutura não for reconstruída e validada. **Não religue nem reutilize a VPS comprometida para restaurar o serviço.**

## Histórico da implantação

A infraestrutura inicial utilizou:

- VPS Hostinger KVM 2 com Ubuntu 24.04 LTS.
- Docker Engine e Docker Compose.
- Dokploy para gerenciamento da aplicação e implantação.
- Docker Swarm e Traefik gerenciados pelo Dokploy.
- Repositório **josevitor10975/pysticker-bot**, branch `master`.
- Arquivo de implantação `compose.production.yml`.
- Imagens Python e Gateway publicadas no GitHub Container Registry (GHCR).
- Redis Cloud e Supabase Storage como serviços externos à VPS.

O projeto Dokploy foi configurado com o provedor GitHub e gatilho **On Push**. Isso significa que o Dokploy pode iniciar o fluxo de implantação quando há push no repositório. O GitHub Actions continua responsável por executar os testes e publicar as imagens GHCR; ele não realiza diretamente o deploy na VPS.

A implantação inicial incluiu os serviços API, worker e Gateway, além da interface HTTP de pareamento do Gateway. O domínio de acesso era gerenciado pelo Traefik/Dokploy. O pareamento Baileys e a persistência da sessão foram configurados no volume do Gateway.

## Arquitetura de produção

- **API:** FastAPI na imagem Python.
- **Worker:** Celery na mesma imagem Python, com concorrência inicial limitada a 1.
- **Gateway:** Node.js + Baileys, em container separado.
- **Redis:** serviço externo configurado por `REDIS_URL` (Redis Cloud).
- **Supabase Storage:** serviço externo para armazenar mídias e resultados.
- **Proxy de entrada:** Traefik gerenciado pelo Dokploy, com roteamento para a interface HTTP de pareamento do Gateway.

A API não publica uma porta diretamente no host pelo Compose. O Gateway acessa a API pela rede interna do Compose. O Redis não é iniciado pelo Compose: API e worker usam a instância externa indicada em `REDIS_URL`.

## Imagens GHCR e CI

Em pushes na `master`, depois que os testes Python e Node.js passam, o workflow `.github/workflows/ci.yml` constrói e publica:

- `ghcr.io/josevitor10975/pysticker-python:latest`
- `ghcr.io/josevitor10975/pysticker-python:sha-<commit>`
- `ghcr.io/josevitor10975/pysticker-gateway:latest`
- `ghcr.io/josevitor10975/pysticker-gateway:sha-<commit>`

Pull Requests executam testes e builds, mas não publicam imagens. A autenticação do workflow usa `GITHUB_TOKEN` com permissão `packages: write`; não é necessário PAT para publicar.

O Dokploy foi configurado separadamente para acompanhar o repositório e disparar a implantação em pushes. A publicação no GHCR e a implantação pelo Dokploy são etapas distintas. Não confunda a conclusão do workflow de CI com a confirmação de que os containers estão saudáveis ou que o bot está conectado ao WhatsApp.

## Configuração da aplicação

O arquivo `compose.production.yml` define API, worker e Gateway. As variáveis de ambiente devem ser fornecidas pelo ambiente seguro de implantação do Dokploy ou por arquivo de ambiente fora do Git.

Variáveis centrais incluem:

- `INTERNAL_API_TOKEN`
- `PAIRING_UI_TOKEN`
- `REDIS_URL`
- `SUPABASE_URL`
- `SUPABASE_SECRET_KEY`
- `AUTHORIZED_GROUPS`
- `PYSTICKER_PYTHON_IMAGE`
- `PYSTICKER_GATEWAY_IMAGE`

O mesmo `INTERNAL_API_TOKEN` deve estar disponível para API e Gateway. `AUTHORIZED_GROUPS` deve conter os JIDs autorizados; lista vazia mantém a política default-deny. `ENABLE_DEV_ROUTES` deve permanecer `false`.

O Compose fornece ao Gateway `PYTHON_API_URL=http://api:8000` e `BAILEYS_AUTH_DIR=/app/.auth`. O diretório de autenticação é persistido no volume nomeado `baileys_auth`.

**Segredos não devem ser registrados no Git, em imagens, logs, documentação ou capturas de tela.** Não copie valores reais de tokens ou URLs de conexão para este documento.

## Atualização de imagens

O workflow publica tags imutáveis `sha-<commit>` e a tag móvel `latest`. Para selecionar uma versão específica, configure as variáveis de imagem no ambiente de implantação:

```env
PYSTICKER_PYTHON_IMAGE=ghcr.io/josevitor10975/pysticker-python:sha-<commit>
PYSTICKER_GATEWAY_IMAGE=ghcr.io/josevitor10975/pysticker-gateway:sha-<commit>
```

Em produção, prefira fixar as duas imagens no mesmo commit para manter API/worker e Gateway alinhados. Registre as tags anteriores antes de atualizar. O rollback documentado é manual: restaure as tags anteriores e execute novamente o pull e a atualização pelo mecanismo de implantação. Não há rollback automático comprovado.

Se os pacotes GHCR estiverem privados, autentique o ambiente de implantação no registry com credencial de leitura de pacotes. Não armazene essa credencial no repositório nem em imagens.

## Pareamento e persistência do WhatsApp

Na implantação inicial, a interface de pareamento do Gateway foi disponibilizada por rota gerenciada pelo Traefik/Dokploy. O acesso deve permanecer protegido por `PAIRING_UI_TOKEN` e restrito a administradores.

O diretório `/app/.auth` é montado no volume nomeado `baileys_auth`; recriar ou atualizar o container não deve apagar a sessão. Não remova esse volume durante atualizações. QR Code e arquivos de autenticação são sensíveis e não devem ser compartilhados.

Na reconstrução, não restaure cegamente dados ou volumes da VPS comprometida. Trate a sessão Baileys anterior como potencialmente exposta e faça um novo pareamento em ambiente limpo, após revisar a conta WhatsApp e os controles de acesso.

## Incidente de segurança e recuperação — 28/12/2026

Em 28/12/2026, o monitoramento de abuso da Hostinger sinalizou um processo suspeito executado na VPS antiga, com consumo elevado de CPU. O processo foi identificado no relatório como `.syscache`. A Hostinger suspendeu a VPS e, após a investigação inicial, foi decidido mantê-la offline preventivamente.

Até a data desta atualização, as evidências fornecidas pela Hostinger não permitem atribuir com segurança a origem do processo ou confirmar o vetor de acesso. Não descreva o evento como falso positivo nem atribua uma família de malware sem evidência.

Medidas de contenção e rotação já realizadas:

- VPS antiga mantida desligada/offline.
- `INTERNAL_API_TOKEN` rotacionado.
- `PAIRING_UI_TOKEN` rotacionado.
- Senha e URL de conexão do Redis Cloud alteradas.
- Segredo do Supabase rotacionado e credenciais antigas removidas; a URL pública do projeto foi mantida como identificador/endpoint, não como segredo.
- Os novos valores precisam ser aplicados e testados no ambiente reconstruído antes de restabelecer o serviço.

### Plano de recuperação

1. Manter a VPS comprometida desligada e não utilizá-la para hospedar novamente o projeto.
2. Preservar evidências e registros do incidente para análise e contato com a Hostinger.
3. Provisionar uma VPS nova ou reinstalada a partir de uma imagem limpa e confiável.
4. Aplicar atualizações do sistema, configurar usuário administrativo sem login root por senha, autenticação SSH por chave e firewall com política de entrada restritiva.
5. Permitir somente as portas estritamente necessárias. Não expor Redis, API interna ou Docker API à internet.
6. Instalar Docker e Dokploy a partir de fontes oficiais e revisar a superfície de administração do painel.
7. Configurar os novos segredos rotacionados no ambiente de implantação; confirmar que os valores antigos não permanecem em serviços, variáveis ou arquivos.
8. Implantar imagens fixadas por SHA, não depender inicialmente de `latest`.
9. Criar volumes novos. Não reutilizar automaticamente volumes, sessão Baileys, arquivos de configuração ou backups da máquina comprometida.
10. Fazer novo pareamento WhatsApp e validar a allowlist de grupos.
11. Executar health checks, logs e smoke tests dos serviços API, worker e Gateway.
12. Validar um fluxo real de criação de figurinha antes de considerar o serviço operacional novamente.
13. Registrar backup/restore, monitoramento, rollback e procedimento de atualização.

## Verificações operacionais

Após um deploy em ambiente limpo, verificar:

```bash
docker compose --env-file .env.production -f compose.production.yml config
docker compose --env-file .env.production -f compose.production.yml ps
docker compose --env-file .env.production -f compose.production.yml logs --tail=100 api worker gateway
```

A configuração deve ser validada antes de iniciar os serviços. Os comandos acima são uma referência para execução com Docker Compose; no ambiente Dokploy, utilize também o estado e os logs apresentados pelo painel.

Verifique pelo menos:

- API saudável no endpoint `/health`.
- Worker conectado ao Redis Cloud e consumindo tarefas.
- Gateway conectado à API interna.
- Sessão Baileys autenticada e persistida.
- Allowlist `AUTHORIZED_GROUPS` aplicada.
- Recebimento, processamento e entrega de uma figurinha em chat autorizado.
- Ausência de exposição pública da API interna, Redis e Docker daemon.

## Persistência e segurança

- `baileys_auth`: credenciais privadas da sessão WhatsApp. Na recuperação do incidente, criar uma sessão nova.
- `rembg_models`: modelos baixados pelo processamento de remoção de fundo.
- Redis e Supabase permanecem externos; backups e disponibilidade desses serviços seguem as políticas dos respectivos provedores.
- Segredos ficam somente no ambiente seguro do servidor/Dokploy, nunca nas imagens ou no Git.
- A API não é publicada diretamente na internet pelo Compose.
- Não use `docker compose down -v`: a opção remove volumes nomeados e pode apagar a sessão Baileys e os modelos baixados.
- A administração do Dokploy, SSH e Traefik deve ser restrita e protegida; não exponha portas de gerenciamento sem necessidade.

## Limites conhecidos

- O GitHub Actions executa CI e publica imagens no GHCR.
- O Dokploy foi configurado para iniciar implantações a partir de pushes, mas health check pós-deploy, aprovação manual, rollback automático e recuperação automática não devem ser considerados garantidos sem validação específica.
- O rollback documentado é manual.
- Backup e restauração dos volumes ainda precisam de procedimento testado.
- As imagens atuais são construídas para `linux/amd64`; suporte ARM64 não está declarado.
- A VPS antiga está offline desde o incidente de 28/12/2026. Até concluir a reconstrução e os testes de aceitação, o estado operacional é **indisponível / recuperação em andamento**.
