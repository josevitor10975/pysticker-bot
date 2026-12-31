<p align="center">
  <img width="420" height="420" alt="pysticker_bot_logo" src="https://github.com/user-attachments/assets/c2113d67-936f-4cea-af0b-3ba6bd26801b" />
</p>

<h1 align="center">PySticker Bot</h1>

<p align="center">
  <strong>Transforme imagens e vídeos em figurinhas para WhatsApp — incluindo figurinhas sonoras.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-Backend-3776AB?logo=python&logoColor=white" alt="Python backend" />
  <img src="https://img.shields.io/badge/Node.js-WhatsApp_Gateway-339933?logo=nodedotjs&logoColor=white" alt="Node.js gateway" />
  <img src="https://img.shields.io/badge/WhatsApp-Baileys-25D366?logo=whatsapp&logoColor=white" alt="WhatsApp Baileys" />
  <img src="https://img.shields.io/badge/Status-MVP-555555" alt="MVP" />
  <a href="https://github.com/josevitor10975/pysticker-bot/actions/workflows/ci.yml"><img src="https://github.com/josevitor10975/pysticker-bot/actions/workflows/ci.yml/badge.svg?branch=master" alt="CI status" /></a>
</p>

<p align="center">
  <a href="#comandos">Comandos</a> ·
  <a href="#processamento-de-mídia">Processamento</a> ·
  <a href="#integração-com-o-whatsapp">Integração</a> ·
  <a href="#roadmap">Roadmap</a>
</p>

---

Bot de WhatsApp com backend em Python para transformar imagens e vídeos em figurinhas. A arquitetura utiliza **Baileys em um serviço Node.js separado** para conectar uma conta do WhatsApp por QR Code, enquanto Python continua responsável pelo processamento de mídia, filas e armazenamento.

O gateway Node.js + Baileys, localizado em `gateway/`, conecta uma conta do WhatsApp por QR Code, recebe mídias e encaminha solicitações autenticadas para `POST /internal/v1/media`. Em 18/12/2026, seis cenários manuais foram aprovados por uma participante externa em sessão real do WhatsApp: sticker estático, remoção de fundo, animação silenciosa, figurinha sonora com sticker e áudio em uma única mensagem, rejeição de vídeo sem áudio no modo `.sound` e descarte de mídias sem comando. Os registros dos terminais Node.js, FastAPI e Celery confirmam o processamento e a entrega. A integração anterior com a WhatsApp Cloud API permanece no código como implementação legada.

## Comandos

O Gateway só responde a comandos em grupos cadastrados em `AUTHORIZED_GROUPS`. Para criação de figurinhas, exige um comando explícito na legenda da própria mídia; sem grupo autorizado ou sem comando válido, a mídia é ignorada antes do download e de qualquer chamada HTTP. O comando textual `.help` é a única consulta sem mídia e não inicia processamento.

- `.make` — recebe uma imagem e gera um sticker WebP estático.
- `.make .clean` — recebe uma imagem e gera um sticker WebP com remoção de fundo.
- `.make .silent` — recebe um vídeo MP4 e gera um sticker WebP animado sem áudio.
- `.make .sound` — recebe um vídeo MP4 com faixa de áudio válida e envia sticker animado e áudio como uma única figurinha sonora Baileys.
- `.help` — em grupos autorizados, exibe a lista de comandos disponíveis. É uma mensagem textual independente e não processa mídia.

As opções são mutuamente exclusivas e usam a sintaxe canônica com ponto. Combinações incompatíveis são rejeitadas. Comandos enviados como resposta/citação a outra mensagem ainda não fazem parte do fluxo validado.

## Backlog de features futuras

Esta seção reúne as features planejadas para versões futuras do PySticker Bot. **As duas funcionalidades abaixo ainda não foram implementadas** e não alteram os comandos ou fluxos atualmente validados.

### 1. Figurinhas sonoras a partir de Reels públicos do Instagram

Permitir a criação de figurinhas sonoras a partir de links de Reels públicos do Instagram usando `.make .sound`. O participante enviará, em uma única mensagem textual, o link do Reel seguido do comando. O Gateway terá um caminho de entrada específico para reconhecer a solicitação, validar a URL e obter a mídia pública por um extrator isolado. Depois da extração, o arquivo seguirá pelo intake autenticado e pelo pipeline atual de vídeo, áudio, Celery e entrega Baileys.

O novo caminho de entrada será aditivo e não alterará o fluxo atual de mídia anexada pelo WhatsApp. Os dois caminhos convergirão para o mesmo intake e pipeline; não está previsto um segundo sistema de processamento nem um novo endpoint público. O escopo inicial não inclui Reels privados, conteúdo que exija autenticação ou outras plataformas. A ferramenta de extração ainda não foi escolhida; sua avaliação técnica, incluindo manutenção, licença, segurança e conformidade com as regras da plataforma, deverá ocorrer antes de qualquer implementação.

O fluxo atual de `.make .sound` com vídeos enviados diretamente pelo WhatsApp permanece inalterado e validado.

Especificação: [docs/requirements/002-instagram-reels-sound-stickers.md](docs/requirements/002-instagram-reels-sound-stickers.md).

### 2. Segmentação de imagens orientada por linguagem natural

Permitir que o participante indique, em linguagem natural, qual objeto deseja manter na figurinha. A feature será uma evolução do comando `.make .clean`: em vez de remover automaticamente o fundo sem saber qual elemento é o foco, o bot interpretará a instrução, localizará o objeto solicitado e usará essa localização para gerar sua máscara de segmentação.

Sintaxe planejada:

```text
.make .select .clean - [Recorta o poodle da imagem]
```

O Gateway deverá extrair e validar a instrução entre colchetes e encaminhá-la junto com a mídia pelo intake existente. No processamento assíncrono, um modelo de visão e linguagem com capacidade de grounding (Qwen-VL é um candidato) interpretará a solicitação e produzirá uma localização espacial, inicialmente uma bounding box. Um adaptador Python validará e converterá as coordenadas para o formato esperado pelo modelo de segmentação (SAM 2 é um candidato), que receberá a imagem original e o prompt espacial para produzir a máscara. O processamento Python aplicará/refinará a máscara e produzirá o WebP com transparência.

Os modelos e o formato exato de inferência ainda precisam ser avaliados. Qwen-VL e SAM 2 são candidatos, não dependências escolhidas ou instaladas; nem todo modelo multimodal retorna coordenadas de grounding no mesmo formato. A integração deverá manter os provedores desacoplados do Gateway. Instruções ausentes, objetos não encontrados ou descrições ambíguas deverão resultar em respostas controladas, sem selecionar silenciosamente um objeto incorreto.

O comando atual `.make .clean` continuará oferecendo a remoção automática convencional; a nova sintaxe adicionará a seleção explícita por descrição. Esta feature permanece em planejamento: não foram adicionados código, modelos, dependências ou configurações.

Especificação: [docs/requirements/003-natural-language-image-segmentation.md](docs/requirements/003-natural-language-image-segmentation.md).

---

## Processamento de mídia

| Entrada          | Processamento                            | Resultado visual / sonoro                    |
| ---------------- | ---------------------------------------- | -------------------------------------------- |
| Imagem           | Pillow, redimensionamento e compressão   | WebP estático 512×512                        |
| Vídeo            | FFmpeg, recorte de duração, escala e FPS | WebP animado quadrado, com limite de tamanho |
| Áudio de vídeo   | FFmpeg, extração e conversão para Opus   | Áudio OGG/Opus mono                          |
| Remoção de fundo | rembg (opcional)                         | Imagem com transparência                     |

O pipeline Python processa imagens e vídeos. No modo `.make .sound`, gera uma animação WebP e extrai/normaliza o áudio para OGG/Opus; o Gateway Baileys recupera os dois artefatos e os envia juntos em uma única chamada `socket.sendMessage(jid, { sticker, sound })`. A entrega e a reprodução foram confirmadas manualmente em sessão real do WhatsApp em 18/12/2026.

## Integração com o WhatsApp

### Arquitetura escolhida

O projeto utiliza **Baileys** em um serviço Node.js independente localizado em `gateway/`. Em 16/12/2026, foi validado em sessão real o recebimento de uma imagem, o processamento até `completed`, o download autenticado do WebP e o envio da figurinha ao chat de origem.

Essa escolha evita depender da WhatsApp Cloud API para o cenário inicial de uso em grupos existentes e não exige uma conta empresarial ou mensalidade de um provedor de API. Baileys é uma biblioteca comunitária e não oficial: não é um produto da Meta e não oferece as mesmas garantias de estabilidade de uma integração oficial.

Responsabilidades previstas:

- **Gateway Node.js + Baileys:** autenticar a conta por QR Code, receber mensagens, identificar o chat e o remetente, obter a mídia e enviar a resposta.
- **FastAPI (Python):** receber solicitações do gateway e coordenar o processamento.
- **Celery + Redis:** executar tarefas de mídia em background e transportar apenas referências e metadados, não os arquivos binários.
- **Supabase Storage:** armazenar temporariamente os arquivos originais em `incoming/` e os resultados em `generated/`.
- **Worker Python:** processar a mídia e devolver ao gateway os arquivos gerados e o contexto necessário para responder no chat correto.

O contexto de cada solicitação deve carregar identificadores como `job_id`, `chat_id`, `message_id` e `sender_id`. Isso permite responder à conversa de origem sem criar, nesta etapa, cadastro, senha ou autenticação individual para cada participante do grupo.

### Fluxo validado — imagem estática

1. Baileys recebe uma mensagem e identifica o comando e a mídia.
2. O gateway encaminha a mídia e os metadados ao backend Python.
3. O backend armazena o original em `incoming/` e publica uma tarefa no Celery.
4. O worker baixa o arquivo, processa a mídia e salva os resultados em `generated/`.
5. O gateway consulta o estado por Polling HTTP e, ao receber `completed`, solicita a saída por endpoint interno autenticado.
6. Python valida a saída, recupera o arquivo do bucket privado e transmite os bytes ao gateway.
7. O gateway envia o WebP como sticker ao mesmo chat de origem usando Baileys.
8. Para `.make .sound`, o Gateway recupera também a saída `audio` e envia sticker e som juntos em uma única mensagem Baileys; esse comportamento foi validado em sessão real em 18/12/2026.

### Sessão e segurança

- Utilizar preferencialmente um **número secundário dedicado ao bot**, não a conta pessoal principal.
- Persistir os arquivos de autenticação do Baileys em armazenamento privado e durável.
- Nunca versionar a pasta de sessão, QR Codes, tokens ou arquivos de credenciais.
- Para descobrir o JID do grupo autorizado, parar o Gateway e executar `cd gateway; npm run groups:list`. O utilitário reutiliza a sessão `BAILEYS_AUTH_DIR`, lista os grupos participantes e procura `TARGET_GROUP_NAME` (padrão `PyStickerBot Grupo`); copiar o JID real retornado para `AUTHORIZED_GROUPS` no `gateway/.env`.
- Restringir o acesso ao serviço gateway e à comunicação entre gateway e API.
- Planejar reconexão, expiração e recuperação da sessão.

Como Baileys automatiza uma sessão do WhatsApp Web por meios não oficiais, a conta pode sofrer restrições ou bloqueios, e mudanças no WhatsApp podem interromper a integração. O projeto de referência também alerta para esse risco. A ausência de mensalidade não significa ausência de risco operacional.

**Referência técnica:** [Baileys — GitHub](https://github.com/WhiskeySockets/Baileys). O projeto de referência de figurinha com som é [wa-audio-sticker-bot](https://github.com/alexarlindo/wa-audio-sticker-bot).

## Feedback ao usuário

Durante a criação de uma figurinha, o bot informa os principais estados da solicitação:

1. **Recebimento:** confirma que a mídia foi recebida.
2. **Processamento:** informa que a mídia está sendo preparada.
3. **Sucesso:** confirma a conclusão somente depois que a API confirma o envio da figurinha e, quando aplicável, do áudio.
4. **Falha:** informa que não foi possível concluir o processamento.

Erros internos são registrados nos logs e não são expostos nas mensagens enviadas ao usuário.

## CI e publicação de imagens

O GitHub Actions executa as suítes automatizadas e, quando elas passam, constrói as imagens Docker:

- **Python:** disponibiliza Redis 7 temporário e FFmpeg, instala `requirements.txt` e executa `python -m pytest -q tests`.
- **Node.js:** instala as dependências travadas em `gateway/package-lock.json` com `npm ci --ignore-scripts` e executa `npm test`.
- **Containers:** constrói a imagem Python e a imagem independente do Gateway usando Docker Buildx.

O workflow em `.github/workflows/ci.yml` é acionado em pushes para `master`, Pull Requests direcionados a `master` e manualmente pela aba **Actions**. O job de containers depende da aprovação dos dois jobs de teste.

Em pushes para `master`, as imagens são publicadas no GitHub Container Registry (GHCR):

- `ghcr.io/josevitor10975/pysticker-python:latest` e `sha-<commit>` — imagem compartilhada pela API FastAPI e pelo worker Celery.
- `ghcr.io/josevitor10975/pysticker-gateway:latest` e `sha-<commit>` — imagem do Gateway Node.js + Baileys.

Pull Requests executam testes e builds, mas não publicam imagens. A publicação usa o `GITHUB_TOKEN` com permissão `packages: write`; não requer PAT próprio. Os testes automatizados não precisam de credenciais reais do WhatsApp, Redis Cloud ou Supabase.

**Entrega contínua:** o GitHub Actions executa os testes e publica as imagens no GHCR. O Dokploy acompanha o repositório e pode disparar implantações a partir de pushes, mas essa etapa é distinta do workflow de CI. O GitHub Actions não acessa diretamente a VPS nem realiza, por si só, o pareamento da sessão Baileys. Após o incidente de segurança de 28/12/2026, o sistema operacional da mesma VPS Hostinger foi reinstalado em ambiente limpo. As credenciais foram rotacionadas, MFA e regras de firewall foram configurados, Docker e Dokploy foram instalados novamente e os três serviços (API, worker e Gateway) voltaram à produção. Em 30/12/2026, o PySticker Bot estava novamente operacional. A causa raiz do processo `.syscache` permanece inconclusiva; consulte [docs/deployment.md](docs/deployment.md) para o histórico e as verificações finais.

---

## Roadmap de desenvolvimento

O desenvolvimento está organizado em três etapas. Os itens são marcados como concluídos somente depois de implementados e validados; a existência de configuração ou estrutura inicial, isoladamente, não significa que uma funcionalidade esteja operacional.

**Resumo do progresso atual**

| Etapa                               | Situação     | Escopo                                                                                                                                                                                    |
| ----------------------------------- | ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Etapa 1 — Feedback ao usuário       | Concluída    | Estados de recebimento, processamento, sucesso e falha.                                                                                                                                   |
| Etapa 2 — Processamento assíncrono  | Em andamento | Pipeline de mídia, Celery/Redis, Supabase Storage e Gateway Baileys implementados e validados nos seis cenários manuais de 18/12/2026. Permanecem pendentes testes de limite, concorrência, idempotência, recuperação e limpeza automática. |
| Etapa 3 — Confiabilidade e operação | Em andamento | A VPS Hostinger foi reinstalada em ambiente limpo após o incidente de 28/12/2026; Docker e Dokploy foram reinstalados e API, worker e Gateway voltaram à produção em 30/12/2026. A recuperação operacional foi concluída; permanecem no backlog melhorias de confiabilidade como idempotência, retries, recuperação, limpeza automática e monitoramento, além das verificações finais de segurança. |

### Infraestrutura e distribuição

Esta frente é acompanhada separadamente das etapas de confiabilidade funcional:

- [x] Criar Dockerfile da API/worker Python e Dockerfile do Gateway.
- [x] Validar os builds das duas imagens no GitHub Actions.
- [x] Publicar automaticamente as imagens no GHCR após os testes passarem em pushes na `master`.
- [x] Criar `compose.production.yml` para API, worker e Gateway, mantendo Redis Cloud e Supabase como dependências externas.
- [x] Validar o pull e a inicialização das imagens em ambiente Linux de produção.
- [x] Provisionar a VPS Hostinger KVM 2 e instalar Docker/Dokploy.
- [x] Realizar a implantação inicial pelo Dokploy e validar a comunicação entre API, worker e Gateway.
- [x] Configurar o domínio de acesso à interface de pareamento do Gateway e validar a sessão WhatsApp.
- [x] Configurar o gatilho de implantação do Dokploy associado a pushes no repositório.
- [x] Reconstruir a VPS em ambiente limpo após o incidente de segurança de 28/12/2026 (sistema operacional reinstalado na mesma VPS).
- [x] Rotacionar e reaplicar as credenciais de produção, ativar MFA e configurar as regras de firewall.
- [x] Reinstalar Docker e Dokploy e colocar API, worker e Gateway novamente em produção.
- [ ] Executar smoke tests e validar a persistência da sessão Baileys na nova infraestrutura.
- [ ] Formalizar health checks pós-deploy, backup/restore e rollback testado.

**Estado da implantação:** PySticker Bot voltou à produção em 30/12/2026. A mesma VPS Hostinger foi reinstalada com sistema operacional limpo; credenciais foram rotacionadas, MFA e firewall configurados, Docker e Dokploy reinstalados e os três serviços implantados novamente. A recuperação operacional está concluída. A causa raiz do processo `.syscache` continua inconclusiva e as verificações finais de segurança permanecem documentadas em [docs/deployment.md](docs/deployment.md).

**Estado técnico atual:** os testes anteriores via Postman comprovaram o processamento isolado de imagem, áudio OGG/Opus e vídeo MP4. Em 18/12/2026, seis testes manuais realizados por uma participante externa validaram a integração real pelo WhatsApp: `.make`, `.make .clean`, `.make .silent`, `.make .sound` com áudio, `.make .sound` sem áudio e mídia sem comando. A figurinha sonora foi enviada em uma única mensagem e sua reprodução foi confirmada. As suítes automatizadas registradas anteriormente passaram com `npm test` (**16 testes**) e `python -m pytest -q tests` (**135 testes**) em 16/12/2026; esses números não representam uma nova execução em 18/12. Os registros anteriores permanecem abaixo como histórico. O webhook da WhatsApp Cloud API permanece como implementação legada e não faz parte do fluxo Baileys validado.

### Backlog consolidado

Esta seção reúne as tarefas que ainda precisam ser realizadas. Ela funciona como uma visão geral do trabalho pendente; os checklists detalhados das etapas abaixo continuam sendo a referência para execução e evidências. Um item só deve ser marcado como concluído após implementação e validação correspondente.

#### Prioridade 1 — Fechar as validações da infraestrutura atual

- [ ] **Teste 5 do endpoint interno:** enviar pelo Postman um arquivo de mídia válido com tamanho superior a 15 MB e confirmar HTTP 413, sem criar objeto em `incoming/` nem publicar tarefa no Celery.
- [x] Confirmar a persistência e leitura do `job-context` no Redis Cloud real, incluindo `chat_id`, `sender_id`, `message_id`, `media_type` e `command` (16/12/2026).
- [ ] Validar a recuperação do `job-context` após reinicialização da API, usando Redis Cloud real.
- [ ] Aguardar os 600 segundos completos e comprovar a expiração automática da associação `pending-media` no Redis Cloud.
- [ ] Corrigir a ordem/atomicidade da autorização no consumo de `pending-media`: garantir que somente o `sender_id` proprietário possa consumir e remover a associação, evitando que uma resposta de outro participante invalide a mídia pendente.
- [ ] Validar `INTERNAL_API_TOKEN` e as credenciais `SUPABASE_URL` / `SUPABASE_SECRET_KEY` em todos os ambientes de execução, sem versionar valores secretos.

#### Prioridade 2 — Validar a integração WhatsApp com Baileys

- [x] Criar o serviço Node.js independente com Baileys, configuração por ambiente e scripts npm.
- [x] Implementar autenticação por QR Code, persistência local da sessão e tratamento de reconexão/desconexão.
- [x] Implementar recepção de imagens, vídeos e áudios OGG/Opus, extração dos identificadores de origem e encaminhamento multipart autenticado para a API Python.
- [x] Adicionar testes unitários para extração de mídia, comandos e metadados do WhatsApp.
- [x] Executar `npm test` localmente: suíte aprovada (**16 passed, 0 failed** em 16/12/2026). A execução real do Gateway com a sessão Baileys também foi concluída.
- [ ] Revisar os scripts de instalação bloqueados pelo npm (`@whiskeysockets/baileys` e `protobufjs`), aprovar somente se necessário e repetir a instalação/testes.
- [x] Configurar o mesmo `INTERNAL_API_TOKEN` no gateway e no backend Python e comprovar chamadas autenticadas reais do Gateway à API (HTTP 202; 16–18/12/2026).
- [x] Conectar uma sessão real do WhatsApp por QR Code e comprovar o recebimento de uma imagem até o HTTP 202 da API, com `job_id`, contexto associado, tarefa consumida pelo Celery e conclusão acompanhada pelo gateway via Polling HTTP (`completed`) em 16/12/2026.
- [ ] Validar o limite de upload e os tipos de mídia em uma execução real do gateway.
- [x] Implementar allowlist de grupos por `AUTHORIZED_GROUPS` com política default deny; grupos fora da lista são ignorados antes do download e do HTTP (18/12/2026).
- [x] Exigir `.make` explícito na legenda; remover o fallback que convertia qualquer mídia em `.make` (18/12/2026).
- [ ] Validar em sessão real que grupos fora de `AUTHORIZED_GROUPS` não geram download, HTTP ou job.
- [x] Validar em sessão real que imagens e vídeos sem comando são ignorados, sem registro no Gateway, requisição à API Python ou tarefa Celery (18/12/2026).

#### Prioridade 3 — Concluir o processamento e a entrega

- [x] Implementar consulta autenticada de estado do job por Polling HTTP (`GET /internal/v1/jobs/{job_id}`), com metadados públicos das saídas e sem exposição de caminhos privados do Storage.
- [x] Fazer o gateway recuperar a saída WebP registrada no job por endpoint interno autenticado e enviar a figurinha estática ao chat de origem (validado em sessão real em 16/12/2026).
- [x] Criar e testar o adaptador de envio composto no Gateway usando a API nativa `socket.sendMessage(jid, { sticker, sound })`.
- [x] Executar o envio com WebP animado e OGG/Opus reais em sessão WhatsApp; confirmar que o áudio está associado à figurinha, sem mensagem separada, e integrar o envio ao fluxo principal (18/12/2026).
- [ ] Diferenciar os estados `processed` e `delivered`, tratando falhas de entrega sem reportar sucesso prematuramente.
- [x] Validar o fluxo ponta a ponta com imagem, vídeo silencioso, vídeo com áudio e remoção de fundo, incluindo a figurinha sonora (seis cenários manuais aprovados em 18/12/2026).
- [ ] Testar concorrência entre chats/usuários, eventos duplicados, reinicializações e falhas em cada etapa.
- [x] Executar as suítes automatizadas após a integração: Gateway Node.js **16 passed** e backend Python **135 passed** (16/12/2026).
- [ ] Remover a integração e as configurações da WhatsApp Cloud API somente depois que a migração Baileys estiver validada.

#### Prioridade 4 — Confiabilidade e operação

- [ ] Implementar idempotência para eventos recebidos e evitar jobs ou envios duplicados.
- [ ] Configurar retries com backoff e distinguir falhas temporárias de permanentes.
- [ ] Definir limites de concorrência e consumo de recursos dos workers.
- [ ] Implementar recuperação de tarefas interrompidas.
- [ ] Implementar limpeza automática de mídias abandonadas e arquivos temporários no Supabase Storage.
- [ ] Melhorar logs e monitoramento operacional.
- [ ] Consolidar a persistência e o rastreamento do ciclo de vida dos jobs.

### Etapa 1 — Feedback ao usuário

**Status: Concluída**

- [x] Enviar mensagem de recebimento.
- [x] Informar quando o processamento começar.
- [x] Enviar confirmação de sucesso após a confirmação da API do WhatsApp.
- [x] Informar falhas sem expor detalhes internos.
- [x] Manter os estados de feedback alinhados ao resultado do processamento.

### Etapa 2 — Processamento assíncrono com Redis e Celery

**Status: Em andamento**

O objetivo desta etapa é manter o processamento pesado fora do ciclo HTTP: o Gateway Baileys encaminha a mídia à API FastAPI, que armazena o original e publica uma tarefa para os workers Celery. O gateway acompanha o job por Polling HTTP. O webhook da WhatsApp Cloud API é uma integração legada separada.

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
- [x] Configurar os tipos MIME permitidos como `image/*`, `video/mp4` e `audio/ogg`.
- [x] Manter o versionamento de objetos desativado.

**Preparação da integração no código:**

- [x] Adicionar `SUPABASE_URL` e `SUPABASE_SECRET_KEY` às configurações da aplicação.
- [x] Documentar as variáveis e seus formatos em `.env.example` e no README.
- [x] Criar testes automatizados para leitura das variáveis e para sua ausência durante a configuração inicial.- [x] Executar `python -m pytest -q`: 19 testes passaram (1 aviso de depreciação emitido por `fastapi/telemetry` via `opentelemetry._logs`).
- [x] Validar localmente a URL raiz do projeto e uma chave secreta válida no ambiente de desenvolvimento.
- [x] Configurar `SUPABASE_URL` e `SUPABASE_SECRET_KEY` no ambiente de produção inicial.
- [x] Após o incidente, rotacionar o segredo do Supabase e configurar os novos valores no ambiente de produção reconstruído (30/12/2026).

**Implementação do Storage:**

- [x] Implementar `app/utils/storage.py` com o SDK oficial `supabase` para upload, download e exclusão no bucket privado.
- [x] Criar testes automatizados com cliente simulado para as operações e validação dos caminhos.
- [x] Executar os testes automatizados no ambiente local: 30 testes passaram (1 aviso de depreciação não bloqueante).
- [x] Executar `python -m scripts.supabase_storage_smoke_test` contra o Supabase real: upload, download, comparação byte a byte, exclusão e confirmação de ausência do objeto aprovados.

**Integração histórica do Storage ao webhook da WhatsApp Cloud API:**

- [x] Criar `app/services/storage_service.py` para centralizar upload, download e limpeza dos objetos de cada job.
- [x] Integrar o recebimento de imagens e vídeos ao prefixo `incoming/<job_id>/`.
- [x] Recuperar o arquivo original do Supabase antes de executar o pipeline atual.
- [x] Enviar os resultados gerados para `generated/<job_id>/`.
- [x] Tentar remover os objetos remotos ao final do processamento.
- [x] Executar a suíte automatizada após a integração e corrigir eventuais regressões: a suíte completa passou com **78 testes aprovados, 0 falhas e 2 warnings em 8,70 segundos**, após a extração do serviço de intake e a inclusão dos testes dedicados de `media_intake.py` (regressão registrada em 12/12/2026).
- [ ] Validar o fluxo completo pelo webhook legado da WhatsApp Cloud API, incluindo envio da figurinha e limpeza dos objetos.
- [x] Validar pela rota de desenvolvimento o processamento assíncrono de vídeo MP4, geração de WebP animado, extração de áudio e armazenamento dos dois resultados no Supabase Storage.
- [ ] Validar pelo webhook/WhatsApp a entrega do WebP animado e do áudio OGG/Opus.
- [x] Configurar e validar as credenciais Supabase no ambiente de produção reconstruído (30/12/2026).

A implementação de armazenamento do webhook legado está presente em `app/api/whatsapp_webhook.py` e `app/services/storage_service.py`. Esse caminho da WhatsApp Cloud API continua síncrono: recebe/baixa a mídia, faz upload para o Storage e executa `process_media()` durante o tratamento da mensagem. Ele não representa o fluxo Baileys atualmente validado, que utiliza `POST /internal/v1/media`, Celery/Redis, Polling HTTP e endpoints internos autenticados para recuperar e entregar o WebP.

**MIME Types do bucket:** configuração concluída no Supabase Storage. O bucket privado `pysticker-media` permite `image/*`, `video/mp4` e `audio/ogg`, mantendo o limite de 15 MB por arquivo. O código identifica as saídas `sticker.webp` (`image/webp`) e `audio.ogg` (`audio/ogg`). O processamento assíncrono de vídeo MP4, incluindo geração do WebP animado, extração do áudio e armazenamento dos dois resultados, já foi validado pela rota de desenvolvimento. A validação pelo webhook e a entrega desses arquivos ao WhatsApp continuam pendentes.
**Nota sobre as credenciais:** após o incidente de segurança de 28/12/2026, as credenciais antigas foram rotacionadas e os novos valores foram configurados no ambiente de produção reconstruído em 30/12/2026. Os valores reais nunca devem ser versionados.

**Fluxo atual de armazenamento (WhatsApp Cloud API, síncrono):**

1. O webhook recebe o evento e baixa a mídia da Cloud API.
2. O original é enviado para `incoming/<job_id>/` no Supabase Storage.
3. Quando chega o comando `.make` (na legenda ou em resposta à mídia), o webhook baixa o objeto para um diretório temporário local.
4. O webhook executa `process_media()` diretamente, sem publicar uma tarefa Celery.
5. O sticker e, quando houver, o áudio são enviados para `generated/<job_id>/`.
6. O cliente da Cloud API envia os arquivos ao chat e o webhook tenta remover os objetos remotos ao final.

A associação entre a mensagem e o objeto remoto é persistida no Redis pela chave versionada `pysticker:pending-media:v1:<message_id>`, com TTL de 10 minutos. O webhook recupera e consome a associação ao receber um comando em resposta à mensagem original; comandos enviados diretamente na legenda removem a associação após iniciar o processamento. Em 15/12/2026, a gravação e recuperação foram validadas com Redis Cloud real, inclusive após reinicialização do processo da API; o consumo com `GETDEL`, a exclusão explícita e a configuração do TTL também foram aprovados. A expiração automática após os 10 minutos ainda está em backlog. A limpeza automática de arquivos abandonados antes de receber `.make` permanece pendente.
Os diretórios `incoming/` e `generated/` são prefixos lógicos dentro do bucket, não diretórios que precisam ser criados manualmente no painel.

**Tarefas Celery de mídia:**

- [x] Criar `app.tasks.media.process_image` para baixar imagens do Storage, gerar WebP e salvar o resultado em `generated/`.
- [x] Criar `app.tasks.media.process_audio` para baixar OGG/Opus, normalizar para Opus mono (até 10 segundos) e salvar `generated/<job_id>/audio.ogg`.
- [x] Criar `app.tasks.media.process_video` para baixar MP4, gerar WebP animado e salvar o áudio extraído quando presente.
- [x] Validar e enfileirar imagens, áudios OGG/Opus e vídeos MP4 separadamente em `POST /dev/test-media`.
- [x] Receber somente `job_id`, `input_object` e a opção `clean`; validar o escopo `incoming/<job_id>/`.
- [x] Baixar a imagem do Supabase para um diretório temporário do worker.
- [x] Reutilizar `process_media()` para gerar a figurinha WebP.
- [x] Enviar o resultado para `generated/<job_id>/sticker.webp`.
- [x] Registrar a tarefa em `app/celery_app.py` e adicionar testes unitários.
- [ ] Executar a suíte completa localmente e corrigir eventuais regressões, incluindo os novos testes de áudio.
- [x] Validar `POST /dev/test-media` com Redis Cloud e worker real, confirmando o download do original e o upload de `sticker.webp` no Supabase Storage.
- [ ] Integrar o webhook ao fluxo assíncrono e preservar os estados de feedback.
- [x] Expandir as tarefas Celery para vídeos MP4, geração de WebP animado e extração/armazenamento opcional de áudio.
- [ ] Integrar a entrega dos resultados ao WhatsApp.

A rota de desenvolvimento publica a tarefa Celery correspondente ao tipo de mídia e retorna HTTP 202 sem aguardar o processamento. Imagem foi validada em 09/12/2026; áudio OGG/Opus e vídeo MP4 foram validados em 11/12/2026 com Redis Cloud, worker real e Supabase Storage. A execução de vídeo gerou `sticker.webp` e `audio.ogg` em aproximadamente 27,67 segundos. A integração assíncrona do webhook e a entrega ao WhatsApp continuam pendentes.

#### 2.3 — Extrair o serviço compartilhado de entrada e enfileiramento

**Passo 1 de 7 — Preparar o núcleo reutilizável**

A rota de desenvolvimento e a entrada Baileys utilizam o mesmo serviço Python `media_intake.py`. Assim, validação, armazenamento e publicação de tarefas não são duplicados.

**Implementação registrada:** o serviço `app/services/media_intake.py` centraliza a validação da mídia e do comando, o upload do original para `incoming/<job_id>/`, a seleção da tarefa Celery e o enfileiramento. A rota `POST /dev/test-media` delega esse fluxo ao serviço e preserva a resposta HTTP 202. As tarefas Celery de imagem, áudio e vídeo permanecem como responsáveis pelo processamento.

- [x] Revisar o fluxo atual de `POST /dev/test-media`.
- [x] Extrair para `app/services/media_intake.py` a validação da mídia, o upload para `incoming/<job_id>/` e a publicação da tarefa Celery.
- [x] Fazer a rota de desenvolvimento chamar esse serviço, preservando o comportamento HTTP 202.
- [x] Manter o processamento de imagem, áudio e vídeo nas tarefas Celery já validadas.
- [x] Atualizar os testes da rota para validar a integração com o serviço compartilhado.
- [x] Criar `tests/test_media_intake.py` com testes unitários dedicados ao serviço.
- [x] Cobrir seleção das tarefas de imagem, áudio e vídeo, opções de comando, validações de MIME/extensão/tamanho, arquivos ausentes ou vazios e falhas de Storage, enfileiramento e limpeza.
- [x] Manter a rota de desenvolvimento desabilitada por padrão e restrita a diagnóstico/regressão.

**Validação automatizada — 12/12/2026:** execução de `python -m pytest -q` concluída com **78 passed, 0 failed, 2 warnings em 8,70 segundos**. Os dois avisos são de depreciação: uso de `opentelemetry._logs` e integração de HTTPX com `starlette.testclient`; não causaram falhas.

**Regressão manual pelo Postman — 12/12/2026:** os três tipos de mídia foram reenviados após a extração do serviço, com API, Redis Cloud, Celery worker e Supabase Storage ativos.

| Mídia | Aceite da API | Execução Celery | Resultado no Storage |
| --- | --- | --- | --- |
| Áudio OGG/Opus | HTTP 202; job `01c2076221054b0183841b15ab367b61` | `process_audio` concluída com sucesso em aproximadamente 4,85 s | `generated/<job_id>/audio.ogg` |
| Imagem | HTTP 202; job `db8a301a2efd4e2a8b064ff17fc6cc93` | `process_image` concluída com sucesso em aproximadamente 4,56 s | `generated/<job_id>/sticker.webp` |
| Vídeo MP4 | HTTP 202; job `4d7cbf766d9a4bc184fa3b26b1b2d36a` | `process_video` concluída com sucesso em aproximadamente 29,24 s | `generated/<job_id>/sticker.webp` e `generated/<job_id>/audio.ogg` |

Em todos os três cenários, a resposta da API confirmou `status: queued`, forneceu `job_id` e `task_id`, e o worker confirmou o download do original e o upload dos resultados com respostas HTTP 200 do Supabase. A resposta HTTP 202 representa aceite/enfileiramento; a conclusão foi confirmada separadamente pelos logs do Celery e pelos objetos no Storage.

**Critério de conclusão:** atendido. A estrutura compartilhada foi implementada, os testes unitários dedicados foram executados, a suíte completa passou e a regressão manual de imagem, áudio e vídeo foi aprovada. A entrada Baileys consome esse mesmo núcleo por meio de `POST /internal/v1/media`, sem duplicar validação, upload ou publicação de tarefas.

#### 2.4 — Definir e implementar o contrato interno Node.js ↔ Python

**Passo 2 de 7 — Contrato aprovado e regressão funcional local validada para áudio, imagem e vídeo.**

A especificação de referência está em `docs/architecture/node-python-contract.md`. O endpoint `POST /internal/v1/media` foi criado em `app/api/internal.py` e registrado na aplicação FastAPI. Ele recebe `multipart/form-data` com `file`, `chat_id`, `sender_id`, `message_id` e `command`, autentica o gateway por Bearer token e delega validação, upload e enfileiramento a `app/services/media_intake.py`.

A credencial é carregada pela variável `INTERNAL_API_TOKEN`; um exemplo sem segredo real foi adicionado ao `.env.example`. Se o token não estiver configurado, o endpoint responde HTTP 503. Credenciais ausentes ou inválidas recebem HTTP 401. O endpoint retorna HTTP 202 com `status`, `job_id`, `media_type` e `command`, sem expor identificadores internos do Celery ou caminhos do Storage.

**Regressão local pelo Postman — 13/12/2026:** a API FastAPI foi iniciada em `http://127.0.0.1:8000`, com o worker Celery 5.7.0 ativo e conectado ao Redis Cloud. Os testes abaixo foram enviados ao endpoint `POST /internal/v1/media`:

| Mídia | Job ID | Celery Task ID | Execução observada | Resultado |
| --- | --- | --- | --- | --- |
| Áudio OGG/Opus | `3f9d6a2a0f0a4f8ba55389db5303c51e` | `5fab66dd-3cad-408b-b213-3316ddc41b4d` | `process_audio` concluída em aproximadamente 5,20 s; download e upload HTTP 200 | `generated/<job_id>/audio.ogg` |
| Imagem | `5d727e5ded9f4a72870d720a2f4e07e5` | `6ec181d3-2e45-4666-8b45-d9e6f3618cec` | `process_image` concluída em aproximadamente 4,65 s; download e upload HTTP 200 | `generated/<job_id>/sticker.webp` (`clean: false`) |
| Vídeo MP4 | `f7cbd9469a004010989fc38ae66af86d` | `f686fed4-3ff5-4b23-ab8d-631304bf2fd1` | `process_video` concluída em aproximadamente 30,63 s; download e upload HTTP 200; tarefa `succeeded` | `generated/<job_id>/sticker.webp` (`animated: true`; `audio_object: None`) |

As três requisições receberam HTTP `202 Accepted` no Postman, com `status: queued`, o respectivo `job_id`, `media_type` e comando `.make`. Os logs do Celery confirmam o estado `succeeded` e os uploads de saída com HTTP 200 para os três tipos. No caso do vídeo, o resultado registrado contém `animated: true` e `audio_object: None`, portanto esta execução gerou a figurinha animada sem um artefato de áudio separado.

**Testes negativos manuais pelo Postman — 13/12/2026 a 15/12/2026:** onze cenários negativos e a verificação de ausência de efeitos colaterais foram executados e aprovados contra `POST /internal/v1/media`, com API local ativa. O teste de campo ausente foi repetido com Bearer Token válido para isolar a validação do corpo. O Teste 5 (arquivo acima de `MAX_UPLOAD_MB` / 15 MB) permanece pendente/ausente por ainda não haver uma imagem válida acima de 15 MB criada para o envio manual.

| Cenário | Resultado observado | Situação |
| --- | --- | --- |
| Authorization ausente | HTTP `401 Unauthorized`; `{"detail":"Credencial inválida."}` | PASS |
| Bearer Token inválido | HTTP `401 Unauthorized`; `{"detail":"Credencial inválida."}` | PASS |
| Campo obrigatório `sender_id` ausente, com token válido | HTTP `422 Unprocessable Content`; resposta FastAPI identifica `body.sender_id` como ausente | PASS |
| Arquivo `.txt` com conteúdo | HTTP `415 Unsupported Media Type`; resposta informa os formatos aceitos | PASS |
| Arquivo vazio (14/12/2026) | HTTP `400 Bad Request`; `{"detail": "O arquivo enviado está vazio."}`; terminal: `INFO: 127.0.0.1:55330 - "POST /internal/v1/media HTTP/1.1" 400 Bad Request` | PASS |
| Mídia válida com comando não suportado (14/12/2026) | HTTP `400 Bad Request`; `{"detail": "Neste fluxo, use .make ou .make clean."}`; terminal: `INFO: 127.0.0.1:60811 - "POST /internal/v1/media HTTP/1.1" 400 Bad Request` | PASS || Campos obrigatórios `chat_id`, `sender_id` e `message_id` ausentes (14/12/2026) | HTTP `422 Unprocessable Content`; resposta FastAPI identifica `body.chat_id`, `body.sender_id` e `body.message_id` como ausentes (`Field required`); terminal: `INFO: 127.0.0.1:50347 - "POST /internal/v1/media HTTP/1.1" 422 Unprocessable Content` | PASS |
| Campo obrigatório `file` ausente (14/12/2026) | HTTP `422 Unprocessable Content`; resposta FastAPI identifica `body.file` como ausente (`Field required`); terminal: `INFO: 127.0.0.1:56743 - "POST /internal/v1/media HTTP/1.1" 422 Unprocessable Content` | PASS |
| Ausência de efeitos colaterais em requisições rejeitadas (14/12/2026) | Envio sem Authorization (`No Auth`) retornou HTTP `401 Unauthorized` (`{"detail": "Credencial inválida."}`); worker Celery ativo desde `22:25:20` (`celery@PCGUERREIRO ready.`) não recebeu nenhuma tarefa durante as rejeições e nenhum objeto foi criado em `incoming/` no Supabase Storage | PASS |
| Falha de Storage com `SUPABASE_SECRET_KEY` inválida (14/12/2026) | HTTP `503 Service Unavailable`; `{"detail": "Não foi possível enfileirar a mídia para processamento."}`; terminal: `INFO: 127.0.0.1:55344 - "POST /internal/v1/media HTTP/1.1" 503 Service Unavailable` | PASS |
| Falha de enfileiramento com `REDIS_URL` indisponível (14/12/2026) | HTTP `503 Service Unavailable`; `{"detail": "Não foi possível enfileirar a mídia para processamento."}`; terminal: `INFO: 127.0.0.1:54967 - "POST /internal/v1/media HTTP/1.1" 503 Service Unavailable` | PASS |
| `INTERNAL_API_TOKEN` não configurado / vazio (15/12/2026) | HTTP `503 Service Unavailable`; `{"detail": "Autenticação interna não está configurada."}`; terminal: `INFO: 127.0.0.1:56127 - "POST /internal/v1/media HTTP/1.1" 503 Service Unavailable` | PASS |
| Arquivo de mídia válido acima de `MAX_UPLOAD_MB` (15 MB) | Não executado (imagem acima de 15 MB ainda não criada) | PENDENTE |

Um primeiro envio do arquivo `.txt` sem conteúdo retornou HTTP `400` com a mensagem de arquivo vazio; esse resultado não foi contabilizado como teste de MIME. O cenário foi repetido com um arquivo `.txt` contendo texto e então retornou HTTP 415, isolando corretamente a validação de formato.

**Limite desta validação:** a ausência de tarefas no Celery e de objetos em `incoming/` foi confirmada com o worker ativo durante as rejeições de 14/12/2026, e os retornos `503` para falhas de Storage, enfileiramento e `INTERNAL_API_TOKEN` ausente foram validados manualmente. Entre os cenários negativos manuais, permanece pendente apenas o Teste 5 (> 15 MB). A persistência dos metadados de origem no fluxo `POST /internal/v1/media` está implementada: `media_intake.py` grava `chat_id`, `sender_id`, `message_id`, tipo e comando no Redis, e as tarefas Celery atualizam o estado do job e registram os objetos de saída. A migração do dicionário legado `PENDING_MEDIA` do webhook WhatsApp Cloud API ainda não foi realizada. A recuperação do `job-context` após reinício da API permanece pendente. A integração Node.js/Baileys foi validada para entrega de imagem estática; os demais cenários permanecem no backlog.

- [x] Criar e aprovar a especificação do contrato.
- [x] Implementar `POST /internal/v1/media` com multipart e metadados obrigatórios.
- [x] Implementar autenticação Bearer por `INTERNAL_API_TOKEN`.
- [x] Reutilizar `media_intake.py` para validação, upload e enfileiramento.
- [x] Aplicar o limite de upload e mapear os erros previstos.
- [x] Criar testes automatizados para autenticação, campos, arquivo vazio, limite, MIME e falhas de intake.
- [x] Executar os testes automatizados localmente e corrigir eventuais falhas — **88 passed, 0 failed, 2 warnings em 13,00 s** (15/12/2026).
- [x] Validar a rota pelo Postman com imagem e confirmar a execução Celery e o objeto `sticker.webp` no Supabase Storage.
- [x] Validar a rota pelo Postman com áudio OGG/Opus e confirmar a execução Celery e o objeto gerado no Supabase Storage.
- [x] Validar a rota pelo Postman com vídeo MP4 e confirmar a execução Celery e o objeto `sticker.webp` animado no Supabase Storage.
**Checklist de regressão negativa — Postman (13/12/2026–15/12/2026):**

- [x] Enviar sem Authorization — HTTP 401.
- [x] Enviar com Bearer Token inválido — HTTP 401.
- [x] Omitir `sender_id` com token válido — HTTP 422.
- [x] Enviar arquivo `.txt` não vazio — HTTP 415.
- [ ] **Teste 5:** enviar arquivo de mídia válido acima de `MAX_UPLOAD_MB` (15 MB) — esperado HTTP 413 *(ausente no momento: imagem acima de 15 MB ainda não criada)*.
- [x] Enviar arquivo vazio — HTTP 400 (`{"detail": "O arquivo enviado está vazio."}`).
- [x] Enviar mídia válida com comando não suportado — HTTP 400 (`{"detail": "Neste fluxo, use .make ou .make clean."}`).
- [x] Omitir outros campos obrigatórios (`chat_id`, `message_id`) — HTTP 422 (`body.chat_id`, `body.sender_id` e `body.message_id` ausentes; `command` usa valor padrão `.make`).
- [x] Omitir o próprio campo `file` — HTTP 422 (`body.file` ausente).
- [x] Confirmar que requisições rejeitadas não criam objetos em `incoming/` nem publicam tarefas no Celery (validado em 14/12/2026 com worker ativo desde `22:25:20` e sem novos objetos no Supabase Storage).
- [x] Exercitar falha de Storage e falha de enfileiramento, confirmando HTTP 503 e limpeza do objeto quando aplicável (falha de Storage e falha de enfileiramento com `REDIS_URL` indisponível validadas em 14/12/2026 com HTTP 503).
- [x] Validar comportamento com `INTERNAL_API_TOKEN` não configurado — HTTP 503 (`{"detail": "Autenticação interna não está configurada."}`).
- [ ] Validar a configuração de `INTERNAL_API_TOKEN` em todos os ambientes de execução. A chamada real pelo gateway foi validada em 16/12/2026.

**Critério de conclusão:** atendido no escopo local. A suíte automatizada foi executada localmente (**88 passed, 0 failed, 2 warnings em 13,00 s** em 15/12/2026), a regressão Postman positiva foi aprovada para imagem, áudio e vídeo, e onze cenários negativos mais a ausência de efeitos colaterais foram validados. Permanecem em backlog o Teste 5 (> 15 MB) e a validação de `INTERNAL_API_TOKEN` em todos os ambientes de execução (seções 2.6 e 2.7).

#### 2.5 — Persistir associações temporárias no Redis

**Passo 3 de 7 — Manter o contexto dos jobs fora da memória da API**

O Redis manterá a correlação entre a solicitação recebida e a conversa que deverá receber a resposta. Os arquivos binários continuarão no Supabase Storage.

- [x] Substituir o dicionário em memória `PENDING_MEDIA` por armazenamento temporário no Redis (`pysticker:pending-media:v1:<message_id>`), com TTL de 600 segundos.
- [x] Associar cada job recebido por `POST /internal/v1/media` ao `chat_id`, `sender_id` e `message_id` de origem.
- [x] Definir chaves e estrutura de dados versionada com namespace por job (`pysticker:job-context:v1:<job_id>`).
- [x] Configurar TTL por `JOB_CONTEXT_TTL_SECONDS` (padrão de 86.400 segundos) para o contexto do job.
- [x] Implementar a persistência das associações `pending-media` fora do processo da API; gravação e recuperação após reinício do processo da API validadas com Redis Cloud real em 15/12/2026.
- [x] Consultar um `job-context` real no Redis Cloud e confirmar os cinco campos obrigatórios, o estado final e o TTL restante (16/12/2026).
- [ ] Validar a recuperação do contexto `job-context` após reinício da API com Redis Cloud real.
- [x] Isolar os arquivos temporários de processamento por job usando `TemporaryDirectory` nas tarefas Celery.
- [x] Criar testes automatizados para gravação, leitura, consumo, exclusão, TTL configurado e rejeição de payloads inválidos.

**Implementação no fluxo de entrada e nas tarefas Celery — 15/12/2026:** `media_intake.py` persiste os metadados de origem (`chat_id`, `sender_id`, `message_id`, `media_type` e `command`) no Redis quando recebe `origin_context`. O contexto utiliza a chave versionada `pysticker:job-context:v1:<job_id>` e TTL configurável por `JOB_CONTEXT_TTL_SECONDS` (padrão de 86.400 segundos). As tarefas de imagem, áudio e vídeo agora atualizam o estado para `processing`, `completed` ou `failed`; quando concluídas, registram também os caminhos dos objetos gerados. A atualização preserva o TTL restante em vez de reiniciá-lo.

**Validação automatizada local — 15/12/2026:** após essas alterações, foram executados os testes de contexto, tarefas de mídia, entrada compartilhada e endpoint interno:

```powershell.\.venv\Scripts\python.exe -m pytest -q tests/test_job_context_store.py tests/test_media_tasks.py tests/test_media_intake.py tests/test_internal_api.py
```

Resultado informado: **56 passed, 0 failed, 2 warnings em 8,50 s**. Os avisos são de depreciação do módulo `opentelemetry._logs` e do uso de HTTPX com `starlette.testclient`; não causaram falhas.

**Validação automatizada local — 15/12/2026:** após a migração do webhook, foram executados os testes de armazenamento de mídias pendentes, integração do webhook, contexto dos jobs, entrada compartilhada e endpoint interno. Comando executado:

```powershell
.\\.venv\\Scripts\\python.exe -m pytest -q tests/test_pending_media_store.py tests/test_whatsapp_pending_media.py tests/test_job_context_store.py tests/test_media_intake.py tests/test_internal_api.py
```

Resultado informado: **57 passed, 0 failed, 2 warnings em 5,79 s**. Os avisos são de depreciação de `opentelemetry._logs` e do uso de HTTPX com `starlette.testclient`; não causaram falhas.

**Validação manual do contexto de job no Redis Cloud real — 16/12/2026:** após uma solicitação de áudio aceita pelo endpoint interno, foi consultada diretamente a chave versionada correspondente ao job usando um pequeno script Python no ambiente virtual do projeto e a configuração `settings.redis_url`. Nenhuma ferramenta adicional, Redis CLI, Redis Insight ou Docker foi necessária.

- Job ID: `8010c7931233426eb214f69ab5d049c9`.
- Chave consultada: `pysticker:job-context:v1:8010c7931233426eb214f69ab5d049c9`.
- Host resolvido pela configuração: `birds-lighthearted-kittenish-25172.db.redis.io`, porta `12111` (sem registrar credenciais).
- Resultado de `GET`: registro encontrado e JSON válido.
- `chat_id`, `sender_id`, `message_id`, `media_type` e `command`: todos presentes.
- `media_type`: `audio`.
- `command`: `.make`.
- `status`: `completed`.
- Resultado de `TTL`: `85.799` segundos restantes, coerente com o TTL padrão de 86.400 segundos (24 horas).

O script exibiu apenas a presença dos identificadores de origem, sem imprimir seus valores. A validação comprova que o contexto foi gravado e recuperado do Redis Cloud real e que o job avançou até o estado `completed`. **Não comprova recuperação após reinício da API**, pois esse cenário ainda não foi executado. O estado `completed` também representa conclusão do processamento no backend, não confirmação de entrega da figurinha ao WhatsApp.

**Validação manual com Redis Cloud real — 15/12/2026:** foram executados testes diretamente no serviço `app/services/pending_media_store.py`, pelo terminal Python (não pelo Postman, pois essas operações são internas e não correspondem a endpoints HTTP).

- [x] Registrar uma associação com `save_pending_media()` e recuperá-la com `get_pending_media()`.
- [x] Reiniciar o processo da API e recuperar a mesma associação no Redis Cloud.
- [x] Consumir a associação com `consume_pending_media()` e confirmar que a chave foi removida (`GETDEL`).
- [x] Excluir explicitamente uma associação com `delete_pending_media()` e confirmar sua ausência.
- [x] Consultar o TTL da chave e confirmar a configuração de **600 segundos (10 minutos)**.
- [ ] **Backlog:** aguardar os 600 segundos completos e confirmar que o Redis remove automaticamente a associação expirada.

**Limitações ainda abertas:** a leitura do `job-context` no Redis Cloud foi confirmada em 16/12/2026, mas a recuperação desse contexto após reinício da API ainda não foi validada. O teste de TTL de `pending-media` confirmou a configuração de 600 segundos, mas não aguardou a expiração automática. A associação temporária do webhook legado foi migrada para Redis, mas o webhook da WhatsApp Cloud API continua síncrono e separado do fluxo Baileys. O Gateway acompanha jobs por Polling HTTP e entrega stickers estáticos e sonoros; a recuperação do acompanhamento após reinício do Gateway permanece pendente.

**Critério de conclusão:** a persistência e leitura do contexto pelo `job_id` no Redis Cloud estão validadas. A recuperação do contexto após reinício da API e do acompanhamento após reinício do Gateway ainda precisa ser comprovada. A entrega de WebP estático e de figurinha sonora foi validada em sessão real em 18/12/2026.
#### 2.6 — Implementar o gateway WhatsApp com Baileys

**Passo 4 de 7 — Criar a camada de comunicação**

O gateway Node.js independente foi criado em `gateway/`. Ele cuida da sessão WhatsApp e da comunicação com a API, sem executar processamento de mídia.

- [x] Criar a estrutura do serviço Node.js independente e declarar suas dependências.
- [x] Integrar Baileys e configurar autenticação por QR Code.
- [x] Persistir a sessão localmente em diretório privado ignorado pelo Git.
- [x] Implementar recepção e download de imagens, vídeos e áudios OGG/Opus.
- [x] Interpretar `.make` na legenda e utilizar esse comando como padrão quando ausente.
- [x] Identificar `chat_id`, `sender_id` e `message_id` de cada evento.
- [x] Encaminhar a mídia à API conforme o contrato da seção 2.4.
- [x] Implementar reconexão e tratamento de sessão desconectada.
- [x] Manter credenciais e arquivos de autenticação fora do Git.
- [x] Adicionar testes unitários para extração de mídia e metadados.
- [x] Instalar as dependências e executar os testes unitários locais: **8 passed, 0 failed** em 16/12/2026. O npm bloqueou os scripts de instalação de `@whiskeysockets/baileys` e `protobufjs`; a revisão/aprovação desses scripts permanece pendente.
- [x] Validar a conexão por QR Code com uma sessão real do WhatsApp e autenticar a conta Baileys (confirmado em 16/12/2026).
- [x] Validar o recebimento de mídias reais pelo gateway em sessão WhatsApp (imagem, vídeo e áudio; confirmação ponta a ponta em 16–18/12/2026).

**Limites conhecidos:** o comando de criação deve estar na legenda da própria mídia; comandos enviados como resposta/citação a outra mensagem ainda não fazem parte do fluxo validado. Os modos `.make .silent` e `.make .sound` estão integrados e foram validados em sessão real.

**Critério de conclusão:** a integração Baileys foi validada em sessão real e voltou a operar na VPS reconstruída em 30/12/2026. A produção está restabelecida; verificações finais de segurança e confiabilidade continuam documentadas no checklist de implantação.

#### 2.7 — Integrar o recebimento real ao fluxo Celery

**Passo 5 de 7 — Conectar Baileys, FastAPI, Storage e workers**

- [x] Criar a rota interna `POST /internal/v1/media` conforme o contrato definido.
- [x] Validar a origem das requisições por Bearer Token compartilhado.
- [x] Reutilizar o serviço compartilhado `media_intake.py`.
- [x] Armazenar a mídia original em `incoming/<job_id>/`.
- [x] Publicar a tarefa Celery correspondente ao tipo de mídia.
- [x] Retornar HTTP 202 ao gateway com `job_id` e confirmação de enfileiramento.
- [x] Manter o processamento pesado fora do ciclo da requisição.
- [x] Manter `POST /dev/test-media` como caminho independente de diagnóstico.
- [x] Configurar o token compartilhado e comprovar uma chamada real originada pelo gateway (HTTP 202; 16/12/2026).
- [x] Confirmar, nessa execução, o contexto no Redis e o consumo da tarefa pelo Celery a partir de mídia recebida no WhatsApp; conclusão acompanhada pelo Gateway via Polling HTTP (16/12/2026).

**Critério de conclusão:** endpoint, cliente, enfileiramento Celery e acompanhamento por Polling HTTP foram validados em sessão real do WhatsApp. A operação foi implantada novamente na VPS reconstruída e voltou à produção em 30/12/2026.


#### 2.8 — Acompanhar a conclusão e entregar pelo WhatsApp

**Passo 6 de 7 — Fechar o ciclo de resposta**

O projeto utiliza Polling HTTP autenticado, não callback. O Gateway consulta `GET /internal/v1/jobs/{job_id}` até receber um estado terminal. Quando o processamento termina, recupera os artefatos pelos endpoints internos autenticados e envia a resposta ao chat de origem.

- [x] Implementar consulta autenticada do estado do job por Polling HTTP.
- [x] Retornar metadados das saídas sem expor caminhos privados do Storage.
- [x] Disponibilizar recuperação autenticada dos artefatos gerados.
- [x] Enviar a figurinha WebP ao mesmo chat de origem.
- [x] Enviar sticker e áudio OGG/Opus juntos em uma única mensagem Baileys quando aplicável.
- [x] Tratar falhas de processamento e não enviar fallback silencioso quando `.make .sound` não possui áudio válido.
- [ ] Persistir e distinguir formalmente os estados `processed` e `delivered`.
- [ ] Recuperar acompanhamentos interrompidos após reinicialização do Gateway.
- [ ] Testar falhas de entrega e reprocessamento sem gerar mensagens duplicadas.

**Critério de conclusão:** o fluxo de Polling, recuperação dos arquivos e entrega ao chat de origem foi validado em sessão real. O rastreamento durável de entrega e a recuperação após reinicialização continuam no backlog.

#### 2.9 — Validar o fluxo ponta a ponta e cenários concorrentes

**Passo 7 de 7 — Comprovar o comportamento real**

- [x] Executar o fluxo completo: WhatsApp → Baileys → FastAPI → Supabase → Celery/Redis → worker → Polling HTTP → Baileys → WhatsApp.
- [x] Validar imagem, áudio e vídeo, incluindo WebP animado e áudio extraído; seis cenários manuais aprovados em sessão real do WhatsApp (18/12/2026).
- [x] Validar o envio no mesmo chat de origem, incluindo a figurinha sonora em uma única mensagem (18/12/2026).
- [ ] Testar solicitações simultâneas de diferentes usuários e conversas.
- [ ] Testar eventos duplicados e garantir que não criem jobs ou envios duplicados.
- [ ] Testar reinicializações da API, worker e gateway durante o ciclo de vida de um job.
- [ ] Testar falhas no download, upload, processamento, Polling HTTP e envio pelo WhatsApp.
- [ ] Validar expiração e limpeza dos arquivos temporários no Storage.
- [ ] Executar a suíte automatizada completa e corrigir regressões.
- [ ] Registrar evidências da validação e atualizar o resumo do roadmap.
- [ ] Remover configurações e dependências da Cloud API somente após validar a migração Baileys.

**Critérios para concluir a Etapa 2**

- A entrada de mensagens não executa processamento pesado.
- Solicitações de usuários diferentes são processadas independentemente.
- O contexto de cada job pode ser recuperado pelo `job_id` enquanto válido.
- Eventos repetidos não provocam processamento ou entrega duplicados.
- O gateway consulta a conclusão por Polling HTTP autenticado.
- O estado de processamento é distinto do estado de entrega.
- Falhas temporárias e permanentes são identificadas e tratadas.
- O fluxo completo possui cobertura de testes automatizados e evidências de execução real.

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
- O Gateway Baileys é um processo Node.js separado; ele não substitui o backend Python nem os workers.
- A aplicação Celery fica em `app/celery_app.py`.
- As configurações são carregadas por variáveis de ambiente em `app/config.py`.

**Estado atual:** Redis e Celery possuem infraestrutura validada. As tarefas `app.tasks.media.process_image`, `app.tasks.media.process_audio` e `app.tasks.media.process_video` foram executadas com worker real. A integração Baileys concluiu seis cenários manuais em sessão real do WhatsApp em 18/12/2026, incluindo entrega e reprodução de figurinha sonora. Permanecem pendentes testes concorrentes e recuperação de acompanhamentos após reinicialização do Gateway. O webhook legado da WhatsApp Cloud API ainda está no código.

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

O comando inicia o worker e consome tarefas da fila. Com o worker ativo, envie uma imagem para `POST /dev/test-media`: a API responde HTTP 202 após publicar a tarefa, e o worker faz o download do original, o processamento e o upload do WebP. Esse fluxo foi validado em 09/12/2026 com Redis Cloud e Supabase Storage.

## Requisitos

### Backend e processamento

- Python 3.12+
- Uma instância Redis acessível (Redis Cloud utilizado neste projeto)
- FFmpeg e FFprobe instalados e disponíveis no PATH
- Credenciais do Supabase Storage

### Gateway WhatsApp

- Node.js 20 ou superior.
- Uma conta WhatsApp para vincular ao gateway por QR Code; recomenda-se um número secundário dedicado.
- Baileys, dotenv, pino e qrcode-terminal (dependências declaradas em `gateway/package.json`).

Não é necessário contratar mensalidade de provedor de API nem configurar CNPJ para a integração Baileys. Essa alternativa é não oficial e está sujeita a bloqueios e alterações de compatibilidade.

## Instalação (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Configure no `.env` as opções do projeto. **Durante a transição**, as credenciais abaixo da WhatsApp Cloud API ainda são utilizadas pelo código atual; elas deixarão de ser necessárias depois que o gateway Baileys substituir a integração antiga.

- `WHATSAPP_TOKEN` (integração atual/legada)
- `WHATSAPP_PHONE_NUMBER_ID` (integração atual/legada)
- `WHATSAPP_VERIFY_TOKEN` (integração atual/legada)
- `WHATSAPP_APP_SECRET` (integração atual/legada)
- `ENABLE_BACKGROUND_REMOVAL`
- `MAX_VIDEO_SECONDS`
- `REDIS_URL`- `CELERY_RESULT_BACKEND` (opcional; por padrão utiliza `REDIS_URL`)
- `SUPABASE_URL`
- `SUPABASE_SECRET_KEY` (somente no backend; nunca versionar)

## Executar a API Python

```powershell
uvicorn app.main:app --reload --port 8000
```

**Integração atual:** enquanto a migração não for concluída, o webhook existente continua vinculado à WhatsApp Cloud API e depende da configuração de callback da Meta.

**Gateway Baileys:** a estrutura está em `gateway/`. Para iniciar, abra outro terminal PowerShell, entre na pasta `gateway`, execute `npm install`, copie `.env.example` para `.env`, configure `INTERNAL_API_TOKEN` com o mesmo valor usado pela API Python e execute `npm start`. Na primeira execução, leia o QR Code com o WhatsApp do número dedicado ao bot. Consulte `gateway/README.md` para os detalhes.

## Testes

Testes automatizados do backend Python (sem acessar serviços externos):

```powershell
pytest -q
```

Teste real do Supabase Storage (requer `SUPABASE_URL` e `SUPABASE_SECRET_KEY` configuradas no `.env`):

```powershell
python -m scripts.supabase_storage_smoke_test
```

O smoke test faz upload de um PNG pequeno, baixa o mesmo objeto, compara o conteúdo e tenta removê-lo ao final. Ele não imprime nem solicita as credenciais.

Testes do gateway Node.js (na pasta `gateway/`):

```powershell
npm test
```

## Estrutura do projeto

```
app/                         # Backend Python atual
├── api/whatsapp_webhook.py
├── celery_app.py
├── commands/parser.py
├── config.py
├── integrations/whatsapp.py
├── services/
│   ├── audio_processor.py
│   ├── background_remover.py
│   ├── image_processor.py
│   ├── media_intake.py
│   ├── media_pipeline.py
│   └── video_processor.py
├── services/storage_service.py
└── utils/storage.py
tests/
gateway/                     # Gateway WhatsApp Node.js + Baileys
├── src/
│   ├── config.js
│   ├── media.js
│   ├── python-api.js
│   ├── whatsapp.js
│   └── index.js
└── test/media.test.js
```

## Limitações e segurança

- O gateway Node.js + Baileys possui conexão real validada e entregou figurinhas WebP estáticas e sonoras ao chat de origem. Em 18/12/2026, seis cenários manuais foram aprovados, incluindo vídeo com áudio enviado como figurinha sonora em uma única mensagem e rejeição de vídeo sem áudio. Recuperação automática após reinicialização e outras validações de confiabilidade permanecem pendentes; o webhook legado continua utilizando a WhatsApp Cloud API.
- A associação entre uma resposta e a mídia original é armazenada no Redis com TTL de 10 minutos; gravação, recuperação após reinício do processo da API, consumo e exclusão foram validados com Redis Cloud real em 15/12/2026. A expiração automática após os 10 minutos permanece em backlog.
- O webhook legado da WhatsApp Cloud API utiliza o Supabase Storage, mas ainda processa a mídia durante a requisição. Esse caminho não é o fluxo Baileys utilizado na implantação de produção.
- O fluxo Baileys de produção publica tarefas de imagem e vídeo no Celery, acompanha os jobs por Polling HTTP e entrega os resultados ao WhatsApp. Os seis cenários manuais foram aprovados em 18/12/2026.
- O webhook legado continua processando a mídia de forma síncrona; a migração do armazenamento das associações para Redis foi implementada, mas não transforma o webhook em fluxo Celery.
- A persistência das associações depende da disponibilidade do Redis. A gravação e leitura do `job-context` foram confirmadas no Redis Cloud real em 16/12/2026, com os cinco campos obrigatórios presentes e TTL restante de 85.799 segundos; a recuperação desse contexto após reinício da API e a expiração automática de `pending-media` ainda estão pendentes.
- Objetos aguardando o comando `.make` podem permanecer no bucket; a limpeza automática de objetos abandonados ainda não foi implementada.
- As credenciais Supabase foram rotacionadas após o incidente e os novos valores foram configurados no ambiente de produção reconstruído em 30/12/2026.
- O bucket `pysticker-media` permite `audio/ogg`, `image/*` e `video/mp4`; o processamento e armazenamento de vídeo e áudio extraído foram validados. A entrega real pelo WhatsApp foi validada para stickers estáticos, animações silenciosas e figurinhas sonoras (sticker + áudio em uma única mensagem) em 18/12/2026.
- O processamento ainda utiliza diretório temporário local para os arquivos baixados e gerados enviados ao WhatsApp.
- Na integração atual, configure `WHATSAPP_APP_SECRET`; a validação de assinatura é permissiva quando essa variável está vazia, apenas para facilitar testes locais.
- O gateway utiliza `INTERNAL_API_TOKEN` para autenticar as chamadas à API Python. Mantenha o mesmo segredo nos dois serviços, use HTTPS fora do ambiente local e nunca versione `gateway/.env` ou `gateway/.auth/`.
- Adicione monitoramento, rate limiting, retries e limites adequados antes de expor o serviço publicamente.
- `.make clean` depende do pacote `rembg` e pode exigir recursos adicionais na primeira execução.

Não publique seu arquivo `.env` nem compartilhe tokens de acesso.

## Primeira figurinha gerada com o Supabase Storage

**Validação concluída em 09/12/2026:** o PySticker Bot processou com sucesso uma imagem real enviada pelo Postman, sem depender do WhatsApp ou do gateway Baileys.

O teste utilizou a rota local `POST /dev/test-media` e confirmou o ciclo completo:

1. Recebimento do arquivo de imagem pelo endpoint.
2. Upload do original para `incoming/<job_id>/` no bucket privado.
3. Download do original armazenado no Supabase.
4. Execução do pipeline de processamento de imagem.
5. Geração do arquivo `sticker.webp`.
6. Upload do resultado para `generated/<job_id>/sticker.webp`.

**Evidências do teste:**

- Resposta HTTP: `200 OK`.- Status retornado: `processed`.
- Tempo observado na requisição: aproximadamente 6,43 segundos.
- Tamanho da imagem recebida: 34.670 bytes.
- Campo `storage_objects_preserved`: `true`.
- Arquivo `sticker.webp` visível e pré-visualizável no bucket `pysticker-media`.

Essa validação comprova o processamento de imagem e a integração da rota de desenvolvimento com o Supabase Storage. A validação separada do Celery, registrada a seguir, comprova o processamento assíncrono até o armazenamento do resultado. **Nenhum desses testes valida o webhook da WhatsApp Cloud API, o envio de figurinhas pelo WhatsApp ou o gateway Baileys**; essas integrações continuam acompanhadas separadamente no roadmap.

## Validação do processamento assíncrono com Celery

**Validado em 09/12/2026:** primeira execução real da tarefa de processamento de imagem com Redis Cloud, Celery Worker e Supabase Storage.

O teste foi iniciado pela rota de desenvolvimento `POST /dev/test-media`. Os logs do worker confirmaram:

1. Worker Celery 5.7.0 iniciado e conectado ao Redis Cloud.
2. Tarefa `app.tasks.media.process_image` recebida (task ID: `36a1de16-9a19-4afe-ade7-2823e09aed4b`).
3. Download do arquivo original em `incoming/2bf4f0d885694d6c8b2577a5fa689a31/fc3ab65ef1e2460aa2e87e9b6d1bceb9.bin`, com resposta HTTP 200.
4. Processamento da imagem e geração de `sticker.webp`.
5. Upload do resultado para `generated/2bf4f0d885694d6c8b2577a5fa689a31/sticker.webp`, com resposta HTTP 200.6. Celery registrou a tarefa como `succeeded`, retornando `status: processed`, em aproximadamente 4,51 segundos.

**Estrutura confirmada no bucket privado `pysticker-media`:**

```text
incoming/
└── 2bf4f0d885694d6c8b2577a5fa689a31/
    └── fc3ab65ef1e2460aa2e87e9b6d1bceb9.bin

generated/
└── 2bf4f0d885694d6c8b2577a5fa689a31/
    └── sticker.webp
```

**Conclusão:** a execução assíncrona da rota de desenvolvimento está validada do aceite da mídia até o armazenamento da figurinha gerada. O processamento ocorre no worker, fora do ciclo de execução da tarefa HTTP. O Redis transporta a tarefa e seus metadados; os arquivos binários permanecem no Supabase Storage.

**Limite deste registro histórico:** este teste da rota de desenvolvimento não utilizou WhatsApp nem Baileys. A entrega real de uma figurinha WebP estática pelo gateway foi validada posteriormente em 16/12/2026; essa evidência está documentada na seção `Entrega real de sticker WebP pelo Gateway`.

## Validação do processamento assíncrono de áudio OGG/Opus

**Validado em 11/12/2026:** execução real da tarefa de áudio com Redis Cloud, Celery Worker 5.7.0 e Supabase Storage.

O teste foi iniciado pela rota de desenvolvimento `POST /dev/test-media`, com um arquivo OGG/Opus. Os logs do worker confirmaram:

1. Worker Celery conectado ao Redis Cloud e pronto para consumir tarefas.
2. Tarefa `app.tasks.media.process_audio` recebida (task ID: `cb8c5c4d-342e-4ca6-90c2-621596c79cd9`).
3. Download do original em `incoming/710c260de12c4ceca0c785cbe74db8d8/0e6701b185c24c7181e817dab33d589e.bin`, com resposta HTTP 200.
4. Execução da normalização do áudio OGG/Opus para o formato de saída previsto pela tarefa.
5. Upload do resultado para `generated/710c260de12c4ceca0c785cbe74db8d8/audio.ogg`, com resposta HTTP 200.
6. Celery registrou a tarefa como `succeeded`, retornando `status: processed`, em aproximadamente **4,67 segundos**.

**Identificadores da execução:**

- Job ID: `710c260de12c4ceca0c785cbe74db8d8`.
- Celery task ID: `cb8c5c4d-342e-4ca6-90c2-621596c79cd9`.
- Tipo de mídia: `audio`.
- Resultado: `generated/710c260de12c4ceca0c785cbe74db8d8/audio.ogg`.

**Estrutura confirmada no bucket privado `pysticker-media`:**

```text
incoming/
└── 710c260de12c4ceca0c785cbe74db8d8/
    └── 0e6701b185c24c7181e817dab33d589e.bin

generated/
└── 710c260de12c4ceca0c785cbe74db8d8/
    └── audio.ogg
```

**Conclusão:** o fluxo assíncrono de áudio está validado do recebimento e enfileiramento até o download, processamento e armazenamento do resultado. O mesmo `job_id` identifica o objeto original e o resultado gerado. O Redis transporta a tarefa e seus metadados; os bytes permanecem no Supabase Storage.

**Limite deste registro histórico:** este teste valida apenas o processamento de áudio OGG/Opus e o armazenamento do resultado. Não valida o envio de áudio pelo WhatsApp nem a montagem de uma figurinha sonora. A entrega de WebP estático a partir de imagem foi validada separadamente em 16/12/2026.


## Validação do processamento assíncrono de vídeo MP4

**Validado em 11/12/2026:** execução real da tarefa de vídeo com Redis Cloud, Celery Worker 5.7.0 e Supabase Storage, iniciada pela rota de desenvolvimento `POST /dev/test-media`.

A API recebeu o arquivo MP4 e respondeu HTTP `202 Accepted`, confirmando o enfileiramento sem aguardar o processamento.

**Identificadores e dados da execução:**

- Job ID: `2ebef8df7d5d417099edf15d2c100aa9`.
- Celery task ID: `6839fdcd-1956-4ede-a44f-33861a2e8a8e`.
- Tipo de mídia: `video`.
- Comando: `.make`.
- Tamanho recebido: 525.518 bytes.
- Tempo de execução do worker: aproximadamente **27,67 segundos**.
- Estado final do Celery: `succeeded`.

**Evidências dos logs do worker:**

1. Worker Celery 5.7.0 conectado ao Redis Cloud e pronto.
2. Tarefa `app.tasks.media.process_video` recebida com o task ID acima.
3. Download do original em `incoming/2ebef8df7d5d417099edf15d2c100aa9/6fe25ce7ef0a4bc994d456d055bd42c6.bin`, com resposta HTTP 200.
4. Geração e upload da figurinha animada `sticker.webp`, com resposta HTTP 200.
5. Extração do áudio do vídeo e upload de `audio.ogg`, com resposta HTTP 200.
6. Celery registrou a tarefa como `succeeded`, retornando `status: processed`, `animated: true`, o caminho do WebP e o caminho do OGG.

**Estrutura confirmada no bucket privado `pysticker-media`:**
```text
incoming/
└── 2ebef8df7d5d417099edf15d2c100aa9/
    └── 6fe25ce7ef0a4bc994d456d055bd42c6.bin

generated/
└── 2ebef8df7d5d417099edf15d2c100aa9/
    ├── sticker.webp
    └── audio.ogg
```

**Conclusão:** o processamento assíncrono de vídeo MP4 está validado pela rota de desenvolvimento, desde o aceite e armazenamento do original até a geração e persistência da figurinha animada e do áudio extraído. Os logs comprovam download e uploads com HTTP 200 e conclusão bem-sucedida da tarefa pelo Celery.

**Limite deste registro histórico:** este teste valida o processamento do vídeo e o armazenamento dos artefatos pela rota de desenvolvimento, não a entrega de WebP animado ou áudio pelo WhatsApp. A sessão real Baileys e a entrega de WebP estático a partir de imagem foram validadas separadamente em 16/12/2026.

## Validação inicial do contrato interno Node.js ↔ Python

**Validado em 13/12/2026:** primeira execução local do endpoint interno `POST /internal/v1/media`, com API FastAPI, Redis Cloud, Celery Worker 5.7.0 e Supabase Storage ativos. O teste foi realizado pelo Postman com uma mídia de áudio OGG/Opus; não houve participação do Node.js nem do Baileys nesta execução.

**Resposta observada no Postman:**

- Método e rota: `POST /internal/v1/media`.
- Resposta HTTP: `202 Accepted`.
- Status: `queued`.
- Job ID: `3f9d6a2a0f0a4f8ba55389db5303c51e`.
- Tipo de mídia: `audio`.
- Comando: `.make`.

```json
{
  "status": "queued",
  "job_id": "3f9d6a2a0f0a4f8ba55389db5303c51e",
  "media_type": "audio",
  "command": ".make"
}
```

**Evidências dos logs da execução:**

1. Uvicorn iniciou a aplicação FastAPI em `http://127.0.0.1:8000`.
2. A requisição `POST /internal/v1/media` foi respondida com HTTP 202.
3. O worker Celery 5.7.0, conectado ao Redis Cloud, recebeu a tarefa `app.tasks.media.process_audio` (task ID: `5fab66dd-3cad-408b-b213-3316ddc41b4d`).
4. O worker baixou o original de `incoming/3f9d6a2a0f0a4f8ba55389db5303c51e/8b3f5a7ce0354578993cc7eac704429f.bin`; o Supabase respondeu HTTP 200.
5. O worker processou o áudio e enviou `generated/3f9d6a2a0f0a4f8ba55389db5303c51e/audio.ogg`; o Supabase respondeu HTTP 200.
6. O Celery registrou a tarefa como `succeeded`, com `status: processed`, em aproximadamente **5,20 segundos**.

**Objeto de saída confirmado no bucket privado `pysticker-media`:**

```text
generated/
└── 3f9d6a2a0f0a4f8ba55389db5303c51e/
    └── audio.ogg
```

O arquivo `audio.ogg` foi visualizado no painel do Supabase Storage, com tamanho exibido de aproximadamente **82,95 KB**.

**Evidências adicionais — imagem e vídeo:** a regressão com imagem gerou `generated/5d727e5ded9f4a72870d720a2f4e07e5/sticker.webp`, com upload HTTP 200 e tarefa Celery concluída em aproximadamente 4,65 segundos. A regressão com vídeo gerou `generated/f7cbd9469a004010989fc38ae66af86d/sticker.webp`, com upload HTTP 200 e tarefa Celery concluída em aproximadamente 30,63 segundos. O retorno da tarefa de vídeo registrou `animated: true` e `audio_object: None`; portanto, não foi produzido arquivo de áudio separado nesta execução.

**Conclusão:** o endpoint interno aceitou as três solicitações e publicou as tarefas para processamento assíncrono. Áudio, imagem e vídeo tiveram processamento concluído e seus resultados persistidos no Storage, confirmados pelos logs do Celery e pelos objetos gerados. O vídeo gerou `sticker.webp` animado em aproximadamente 30,63 segundos; o retorno da tarefa registrou `audio_object: None`.

**Limite deste registro histórico:** as chamadas desta execução foram feitas pelo Postman, não por um cliente Node.js. Portanto, este teste isolado não comprova a integração entre processos Node.js e Python nem o recebimento pelo Baileys. A integração real de imagem e a entrega de WebP estático foram validadas posteriormente em 16/12/2026; a persistência do contexto no Redis também possui validação independente registrada na seção 2.5. Os cenários negativos de autenticação e validação estão documentados acima.

---

## Teste manual de imagem e áudio pelo Postman (somente desenvolvimento)

A API oferece uma rota auxiliar para validar o **upload e o enfileiramento** de imagens, áudios OGG/Opus e vídeos MP4 sem WhatsApp e sem Baileys. Ela não processa a mídia durante a requisição nem envia mensagens. Por segurança, a rota não é registrada por padrão: habilite-a somente no ambiente local adicionando ao seu `.env`:

```env
ENABLE_DEV_ROUTES=true
```

Mantenha `ENABLE_DEV_ROUTES=false` (ou ausente) em produção. Reinicie a API após alterar o valor.

Com a API iniciada em `http://127.0.0.1:8000`, configure no Postman:

- Método: `POST`
- URL: `http://127.0.0.1:8000/dev/test-media`
- Body: `form-data`
- Campo `file`: tipo **File**. Aceita imagens JPEG, PNG, WebP e GIF (`image/jpeg`, `image/png`, `image/webp`, `image/gif`) áudio OGG/Opus (`audio/ogg`, extensão `.ogg`) ou vídeo MP4 (`video/mp4`, extensão `.mp4`).
- Campo `command`: tipo **Text**, valor `.make`. Para imagens, também aceita `.make clean`; áudio e vídeo não aceitam remoção de fundo.

O limite de upload é o valor de `MAX_UPLOAD_MB`. A API envia o original para `incoming/<job_id>/` e publica a tarefa correspondente ao tipo de mídia, contendo somente identificadores, caminho do objeto e, para imagens, a opção `clean`; os bytes nunca passam pelo Redis. Imagens são processadas por `app.tasks.media.process_image`; áudios OGG/Opus por `app.tasks.media.process_audio`, que normaliza o áudio para Opus mono com duração máxima de 10 segundos; e vídeos MP4 por `app.tasks.media.process_video`, que gera `generated/<job_id>/sticker.webp` e, quando há faixa sonora, `generated/<job_id>/audio.ogg`. Em caso de falha ao publicar a tarefa, a rota tenta remover o objeto enviado e responde HTTP 503.

Resposta de aceite (exemplo para áudio; para imagem, `media_type` será `image`):

```json
{
  "status": "queued",
  "message": "Media accepted for processing",
  "job_id": "<identificador>",
  "task_id": "<identificador-celery>",
  "input_object": "incoming/<job_id>/<media_id>.bin",
  "media_type": "audio",
  "command": ".make",
  "size_bytes": 12345,
  "storage_objects_preserved": true
}
```
A resposta HTTP é `202 Accepted`: confirma que a tarefa foi publicada na fila, não que o processamento terminou. Para imagens, o resultado é `generated/<job_id>/sticker.webp`; para áudio, `generated/<job_id>/audio.ogg`; para vídeo, `generated/<job_id>/sticker.webp` e, opcionalmente, `generated/<job_id>/audio.ogg`. Consulte os logs do worker para acompanhar a execução. A rota não substitui o webhook nem testa o envio pelo WhatsApp. Desabilite-a após concluir os testes locais.

## Acompanhamento de jobs por Polling HTTP

O gateway Baileys utiliza Polling HTTP para acompanhar o processamento aceito por `POST /internal/v1/media`. Após receber o `job_id`, consulta `GET /internal/v1/jobs/{job_id}` com autenticação Bearer até o backend retornar `completed` ou `failed`.

Configurações opcionais no `gateway/.env`:

- `JOB_POLL_INTERVAL_MS=2000` — intervalo entre consultas (2 segundos por padrão).
- `JOB_POLL_TIMEOUT_MS=300000` — tempo máximo de acompanhamento (5 minutos por padrão).
- `API_TIMEOUT_MS=60000` — timeout individual de cada chamada HTTP.

O endpoint de consulta retorna o estado, a origem da mensagem e metadados públicos das saídas, sem expor caminhos privados do Storage. Para jobs concluídos, `GET /internal/v1/jobs/{job_id}/outputs/{output_id}` permite baixar somente uma saída registrada naquele job, usando Bearer interno. O gateway usa esse endpoint para recuperar `sticker.webp` e enviar a figurinha pelo Baileys; o download e o envio foram validados em sessão real em 16/12/2026.

**Estado desta validação histórica:** em 16/12/2026 foram comprovados o recebimento, o processamento assíncrono, o Polling HTTP, o download autenticado e o envio de sticker WebP estático. A entrega de vídeos silenciosos e figurinhas sonoras foi validada posteriormente, em 18/12/2026, na seção de validação ponta a ponta. O acompanhamento do job permanece em memória e não é recuperado automaticamente após reinicialização do Gateway.

### Evidência ponta a ponta — Baileys + Polling HTTP

**Validado em 16/12/2026:** execução real com uma sessão autenticada do WhatsApp, Gateway Node.js + Baileys, FastAPI, Redis Cloud, worker Celery 5.7.0 e Supabase Storage.

**Identificador da execução:**

- Job ID: `73984bc052fc4cccbcdbe6b25375619e`.
- Tipo de mídia: `image`.
- Comando: `.make`.
- Mensagem de origem: `AC4D08822C88779399C2730BB14FA625`.

**Evidências do Gateway Node.js:**

1. Baileys conectou ao WhatsApp e registrou a sessão como conectada.
2. O gateway recebeu a imagem e registrou `Mídia recebida do WhatsApp.`.
3. A API Python aceitou a mídia com `status: queued` e HTTP 202, retornando o job ID acima.
4. O gateway consultou `GET /internal/v1/jobs/{job_id}` por Polling HTTP.
5. O acompanhamento terminou com `status: completed`; o gateway identificou a saída `sticker.webp`, tipo `sticker` e MIME `image/webp`.

**Evidências da API e do worker Celery:**

1. FastAPI registrou `POST /internal/v1/media` com HTTP 202 e consultas `GET /internal/v1/jobs/{job_id}` com HTTP 200.
2. O worker Celery 5.7.0 recebeu a tarefa `app.tasks.media.process_image` (task ID: `c5d5d36a-bce7-4407-be0e-7ebe8ed08a5b`).
3. O worker baixou o original de `incoming/73984bc052fc4cccbcdbe6b25375619e/da9b6874aec74de88fdba4184bf2405e.bin`, com resposta HTTP 200 do Supabase.
4. O worker enviou `generated/73984bc052fc4cccbcdbe6b25375619e/sticker.webp`, também com resposta HTTP 200.
5. A tarefa terminou como `succeeded` em aproximadamente **4,73 segundos**, retornando `status: processed` e `clean: false`.

**Saída identificada pelo gateway:**

```json
{
  "id": "sticker",
  "kind": "sticker",
  "mime_type": "image/webp",
  "filename": "sticker.webp"
}
```

**Testes automatizados da primeira validação de recebimento/processamento em 16/12/2026 (registro histórico):**

| Suíte | Comando | Resultado |
| --- | --- | --- |
| Gateway Node.js | `npm test` | **13 passed, 0 failed** |
| Backend Python | `python -m pytest -q tests` | **126 passed, 0 failed** |
| Total | — | **139 passed, 0 failed** |

A execução posterior de entrega real, documentada abaixo, passou com 16 testes Node.js e 135 testes Python.

O backend reportou dois avisos de depreciação; não houve falhas nos testes.

**Conclusão:** o fluxo de recebimento e processamento está validado com uma sessão real do WhatsApp: Baileys → Gateway Node.js → API Python → Celery/Redis → Supabase Storage, com retorno do estado ao gateway por Polling HTTP até `completed`.

**Limite desta validação histórica:** esta execução comprovou recebimento e processamento até `completed`, mas não incluiu download nem envio do arquivo. A entrega real foi validada em uma execução posterior, documentada na seção `Entrega real de sticker WebP pelo Gateway`. A recuperação automática do acompanhamento após reinicialização do Gateway continua pendente; a entrega sonora foi validada posteriormente em 18/12/2026.
.

## Implementação inicial da entrega de sticker pelo Gateway

**Implementação concluída e entrega real validada em 16/12/2026.**

- A API interna oferece `GET /internal/v1/jobs/{job_id}/outputs/{output_id}`, protegido pelo mesmo Bearer interno.
- O backend só permite baixar saídas registradas no contexto de um job concluído. O identificador público é convertido em nome de arquivo conhecido pelo Python; o Gateway não recebe caminhos privados nem credenciais do Supabase.
- O arquivo é recuperado do bucket privado e transmitido como resposta binária, com MIME e nome de arquivo definidos pelo backend.
- O Gateway baixa a saída `sticker` como `image/webp` e chama `socket.sendMessage` para enviar a figurinha ao `chat_id` original.
- A API não permite baixar uma saída de outro job nem solicitar caminhos arbitrários.
- Na implementação inicial desta etapa, a saída de áudio OGG/Opus podia ser recuperada pelo endpoint, mas ainda não era enviada como figurinha sonora sincronizada. Essa limitação foi resolvida e validada no fluxo principal em 18/12/2026.

## Validação do processamento de vídeo com áudio pelo Gateway

**Validado em 17/12/2026:** teste realizado por uma participante externa usando uma sessão real do WhatsApp conectada ao Gateway Baileys. A API FastAPI, o Redis Cloud, o worker Celery 5.7.0 e o Supabase Storage estavam ativos.

**Job ID:** `8c9b0dd73bc94d80aa0057d0b5960ff3`.

**Evidências do Uvicorn:**
- `POST /internal/v1/media` respondeu HTTP `202 Accepted`.
- O Gateway consultou `GET /internal/v1/jobs/{job_id}` por Polling HTTP.
- O Gateway baixou `GET /internal/v1/jobs/{job_id}/outputs/sticker`, com HTTP `200 OK`.

**Evidências do Celery:**
- A tarefa `app.tasks.media.process_video` foi recebida e concluída com estado `succeeded`.
- O worker baixou o vídeo original do prefixo `incoming/<job_id>/`.
- O upload de `generated/<job_id>/sticker.webp` respondeu HTTP `200 OK`.
- O upload de `generated/<job_id>/audio.ogg` respondeu HTTP `200 OK`.
- O retorno da tarefa incluiu `animated: true` e `audio_object` apontando para o OGG gerado.
- O processamento levou aproximadamente **106,45 segundos**.

**Conclusão:** o pipeline Python processou o vídeo, gerou a animação WebP e extraiu/armazenou o áudio OGG/Opus no mesmo job. O teste também confirmou que o Gateway recuperou e enviou a saída WebP. Entretanto, o Gateway ainda seleciona apenas a saída `kind: sticker` e não baixa nem envia a saída de áudio. Portanto, esta execução **não valida a entrega de uma figurinha sonora**.

**Próxima etapa:** executar a POC isolada documentada em `gateway/README.md`, usando um WebP animado e OGG/Opus reais, e verificar a reprodução como uma única figurinha sonora no WhatsApp.

---

## Entrega real de sticker WebP pelo Gateway

**Validado em 16/12/2026:** uma imagem enviada em uma sessão real do WhatsApp percorreu o Gateway Node.js + Baileys, a API FastAPI, Celery/Redis Cloud e Supabase Storage. Após o processamento, o gateway recuperou a saída por endpoint interno autenticado e enviou a figurinha WebP estática ao mesmo chat de origem.

**Etapas observadas:**

1. Baileys recebeu a imagem na sessão autenticada.
2. O Gateway encaminhou a mídia e os metadados para `POST /internal/v1/media`; a API respondeu HTTP `202 Accepted` com `job_id`.
3. O worker Celery processou a imagem e armazenou `sticker.webp` em `generated/<job_id>/` no bucket privado.
4. O Gateway consultou `GET /internal/v1/jobs/{job_id}` por Polling HTTP até `completed`.
5. O Gateway baixou a saída registrada por `GET /internal/v1/jobs/{job_id}/outputs/{output_id}`, com autenticação Bearer.
6. Baileys enviou o arquivo WebP como figurinha ao chat de origem.

**Testes automatizados registrados na mesma etapa:**

| Suíte | Comando | Resultado |
| --- | --- | --- |
| Gateway Node.js | `npm test` | **16 passed, 0 failed** |
| Backend Python | `python -m pytest -q tests` | **135 passed, 0 failed** |

**Limites desta validação específica:** a execução documentada nesta seção comprova a entrega de uma figurinha WebP estática gerada a partir de imagem. A entrega de vídeo silencioso e de figurinha sonora sincronizada foi comprovada posteriormente em seis cenários manuais em 18/12/2026. Processamento concorrente, idempotência e recuperação automática após reinicialização do Gateway ou da API permanecem no backlog.


## Segurança de entrada do Gateway — allowlist e comando explícito

**Implementação e testes unitários registrados na `master` em 18/12/2026.** O descarte de mídias sem comando foi confirmado em sessão real na mesma data. A validação em sessão real da allowlist com grupos autorizados e não autorizados permanece pendente. A implantação inicial em VPS não substitui essa validação específica de segurança.

- `gateway/src/config.js` carrega `AUTHORIZED_GROUPS` como lista de JIDs `@g.us`; lista vazia significa nenhum grupo autorizado.
- `gateway/src/whatsapp.js` verifica o grupo antes de extrair/baixar mídia e antes de chamar a API Python.
- `gateway/src/media.js` não aplica mais `.make` implicitamente; legenda sem comando válido retorna `null`.
- Testes unitários cobrem o matcher de comando e a allowlist.
- Baileys ainda recebe eventos da conta WhatsApp conectada. O isolamento é aplicado pelo Gateway: eventos de outros grupos são descartados localmente antes de download e HTTP.

**Configuração local:** adicione ao `gateway/.env` o JID exato do grupo permitido:

```env
AUTHORIZED_GROUPS=120363000000000000@g.us
```

Use o JID real retornado pelo Baileys; o valor acima é apenas ilustrativo. Não marque a validação como concluída até testar grupo autorizado, grupo não autorizado e mídia sem `.make` com a sessão real.

## Prova de conceito isolada — figurinha sonora Baileys

Em 17/12/2026, foi adicionada uma POC isolada no Gateway, sem modificar o fluxo de produção:

- Adaptador: `gateway/src/experiments/audio-sticker/send-audio-sticker.js`.
- Testes: `gateway/test/audio-sticker.test.js`.
- Runner manual com proteção explícita contra envio acidental: `gateway/src/experiments/audio-sticker/run-poc.js`.
- Comando: `npm run poc:audio-sticker`, executado dentro de `gateway/`.

A POC utiliza a API nativa do Baileys 7.2.3, `socket.sendMessage(chatJid, { sticker, sound })`. O helper oficial associa o áudio ao sticker e monta a mensagem composta. O caminho nativo não exige construir manualmente o protobuf nem inserir `sound-sha256` no EXIF. O Baileys valida áudio OGG/Opus ou MP4/M4A, tamanho máximo de 1.000.000 bytes e duração máxima de 30 segundos.

**Estado desta POC isolada:** o experimento permaneceu separado do fluxo principal e seu estado não deve ser confundido com a integração de produção. Posteriormente, o fluxo principal foi integrado e validado em sessão real em 18/12/2026, conforme a seção de validação ponta a ponta acima. Consulte [gateway/README.md](gateway/README.md) para os detalhes do experimento.

## Validação manual ponta a ponta pelo WhatsApp — 18/12/2026

**Resultado: 6/6 cenários aprovados.** A validação foi executada por uma participante externa usando o bot em uma sessão real do WhatsApp, com Gateway Node.js, FastAPI, Redis Cloud, Celery 5.7.0 e Supabase Storage ativos.

| # | Cenário | Evidência técnica | Resultado |
| --- | --- | --- | --- |
| 1 | `.make` com imagem | Job `f847bfb77430435fb39e35592c5ef6fa`; `process_image` gerou `sticker.webp`, com `clean: false`; Gateway enviou o sticker ao chat de origem. | PASS |
| 2 | `.make .clean` com imagem | Job `7159fd6f6668489e8c5ed06af78b1b10`; `process_image` gerou `sticker.webp`, com `clean: true`; Gateway enviou o sticker. | PASS |
| 3 | `.make .silent` com vídeo | Job `462f731585934f068640e675767c0c30`; `process_video` retornou `animated: true`, `audio_object: null` e `include_audio: false`; Gateway enviou a animação sem som. | PASS |
| 4 | `.make .sound` com vídeo com áudio | Job `c2b44ce522c34a7695b130df1acc3960`; worker gerou `sticker.webp` e `audio.ogg`, com `include_audio: true`; Gateway registrou `Figurinha sonora enviada em uma única mensagem.`; reprodução confirmada pela participante. | PASS |
| 5 | `.make .sound` com vídeo sem áudio | Job `4a0e7c9b3a8146a495c086214b80a08a`; pipeline lançou `ValueError: .make .sound exige um vídeo com faixa de áudio válida.`; Gateway registrou falha e não enviou sticker silencioso como fallback. | PASS |
| 6 | Imagem e vídeo sem comando | A participante enviou as mídias sem comando; o Gateway não registrou recebimento, não chamou a API Python e não publicou tarefa Celery. A ausência de logs é o comportamento esperado para o descarte local. | PASS |

### Evidências complementares dos terminais

- **Celery:** worker 5.7.0 conectado ao Redis Cloud; tarefas `process_image` e `process_video` concluídas com `succeeded` nos quatro cenários válidos. O cenário sem áudio terminou com falha explícita, conforme esperado.
- **Gateway Node.js:** conexão Baileys estabelecida; logs registram os quatro jobs válidos, a entrega dos stickers e a entrega conjunta `stickerOutputId: "sticker"` + `soundOutputId: "audio"` em uma única mensagem. No cenário sem áudio, o Gateway registrou `O processamento da mídia falhou.`.
- **FastAPI:** recebeu `POST /internal/v1/media` com HTTP 202, acompanhou os jobs por `GET /internal/v1/jobs/{job_id}` com HTTP 200 e entregou as saídas pelos endpoints autenticados. No teste sem comando não houve requisição, conforme esperado.
- **Armazenamento:** os artefatos válidos foram enviados ao bucket privado `pysticker-media` sob `generated/<job_id>/`.

**Limites desta validação:** os seis cenários comprovam o comportamento funcional observado em uma sessão real. Não substituem testes de concorrência, idempotência, recuperação após reinicialização, expiração de contexto, teste de upload acima de 15 MB ou validação de grupos não autorizados. Nenhuma nova execução de `npm test` ou `pytest` foi registrada nesta rodada manual.
