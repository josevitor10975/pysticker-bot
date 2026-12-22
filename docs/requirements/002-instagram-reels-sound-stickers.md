# Feature 002 — Figurinhas sonoras a partir de Reels públicos do Instagram

**Status:** Planejada — especificação documental; nenhuma implementação iniciada.  
**Prioridade:** A definir.  
**Comando:** `.make .sound` (URL do Reel público e comando na mesma mensagem textual do WhatsApp).

## 1. Objetivo

Permitir que participantes de grupos autorizados enviem um link de um Reel público do Instagram junto ao comando `.make .sound`. O PySticker Bot deverá obter a mídia elegível, validar a presença de uma faixa de áudio e reutilizar o pipeline existente para produzir e enviar uma figurinha sonora.

A funcionalidade amplia as formas de entrada de mídia. Não substitui nem altera o fluxo já validado em que o usuário envia diretamente um vídeo pelo WhatsApp.

## 2. Escopo da primeira versão

### Incluído

- Links de Reels **públicos** do Instagram.
- Acionamento explícito por `.make .sound`.
- Recebimento de uma mensagem textual do WhatsApp contendo exatamente um link de Reel e o comando `.make .sound`.
- Tratamento da mensagem textual por um caminho de entrada próprio no Gateway, separado do fluxo de mensagens com mídia anexada.
- Validação do formato e do domínio antes de qualquer tentativa de extração.
- Extração da mídia por um componente isolado do Gateway.
- Verificação de que o resultado é um vídeo compatível e contém uma faixa de áudio válida.
- Encaminhamento do arquivo obtido ao fluxo interno já existente de intake, Celery, Redis, Supabase Storage e processamento Python.
- Entrega do sticker animado e do áudio juntos, usando o comportamento Baileys já validado.
- Mensagens claras para links inválidos, conteúdo indisponível, conteúdo privado, ausência de áudio, limites excedidos e falhas temporárias.

### Fora do escopo

- Reels privados, conteúdo que exija login, cookies, sessão autenticada ou qualquer forma de contornar controles de acesso.
- Publicações, Stories, lives, perfis, carrosséis e links genéricos do Instagram que não representem um Reel público.
- YouTube, TikTok, Facebook ou outras plataformas.
- Comandos `.make`, `.make .clean` e `.make .silent` a partir de links.
- Alterações no pipeline de processamento de vídeos enviados diretamente pelo WhatsApp.
- Uso de IA para interpretar, editar ou gerar a mídia.

## 3. Experiência esperada

O participante envia, em uma única mensagem textual, um link de Reel público seguido do comando:

```text
https://www.instagram.com/reel/IDENTIFICADOR/
.make .sound
```

O Gateway reconhece a mensagem textual pelo caminho de entrada específico para links, identifica o comando explícito e valida que há exatamente uma URL elegível. O bot informa o recebimento e o processamento; após a conclusão e a confirmação da entrega, envia a figurinha sonora no chat de origem. Mensagens comuns sem o comando não iniciam extração, download, chamadas à API ou jobs.

O formato acima é uma proposta de entrada para a feature. A compatibilidade com variações de URL (por exemplo, links curtos ou parâmetros de compartilhamento) deverá ser definida e testada na implementação, sem aceitar domínios arbitrários.

## 4. Fluxo funcional proposto

1. Baileys recebe uma mensagem textual em um grupo autorizado.
2. Um caminho de entrada específico do Gateway detecta a presença do comando `.make .sound` e extrai a URL do texto, sem alterar o caminho atual de mensagens com mídia anexada.
3. O Gateway valida o esquema HTTPS, o host permitido e o formato de Reel suportado.
4. Um serviço de extração independente obtém a mídia pública, sem autenticação e sem contornar restrições.
5. O serviço aplica limites de tempo, tamanho e tipo de conteúdo e produz um arquivo temporário controlado.
6. O Gateway encaminha o arquivo extraído e os metadados de origem ao endpoint interno autenticado `POST /internal/v1/media`, reutilizando o contrato de intake existente. A entrada por URL é distinta no Gateway, mas converge para o mesmo intake e pipeline; não pressupõe um segundo pipeline nem um novo endpoint público.
7. FastAPI, Celery e o worker processam o vídeo pelo pipeline já existente.
8. O Gateway acompanha o job pelo Polling HTTP, recupera os artefatos e envia sticker e áudio juntos ao chat de origem.
9. Os arquivos temporários da extração são removidos em caminhos de sucesso e falha.

A extração deve permanecer isolada do processamento Python. O extrator não deve implementar conversão para WebP ou normalização de áudio: essas responsabilidades continuam no pipeline atual.

## 5. Responsabilidades por componente

| Componente | Responsabilidade prevista |
| --- | --- |
| Gateway Node.js + Baileys | Manter o fluxo atual de mídia anexada e adicionar uma rota lógica de entrada para mensagens textuais com link + `.make .sound`; aplicar autorização do grupo, validar a URL, preservar chat/remetente/mensagem e entregar o resultado. |
| Serviço de extração Instagram | Resolver e obter somente mídia pública elegível, aplicar limites e entregar arquivo temporário validado. |
| FastAPI | Receber a mídia pelo contrato interno autenticado e delegar ao serviço compartilhado de intake. |
| Celery + Redis | Executar e coordenar o processamento assíncrono existente. |
| Supabase Storage | Armazenar temporariamente o original e os artefatos do job, conforme o fluxo atual. |
| Worker Python + FFmpeg | Gerar WebP animado e extrair/normalizar o áudio para OGG/Opus. |

O local exato de execução do extrator (dentro do Gateway ou como módulo/serviço auxiliar) permanece uma decisão técnica a ser tomada após avaliar ferramentas, dependências, licenças e manutenção.

## 6. Regras e validações

- O grupo deve estar em `AUTHORIZED_GROUPS`; a política continua sendo default-deny.
- O comando `.make .sound` é obrigatório e deve estar na mesma mensagem textual que contém o link. Links sem comando não iniciam extração, download, chamadas à API nem jobs.
- A nova entrada textual deve aceitar uma única URL elegível por mensagem; mensagens com múltiplos links ou múltiplas solicitações devem ser rejeitadas de forma segura.
- A nova entrada não deve interceptar nem modificar o processamento atual de imagens e vídeos anexados ao WhatsApp.
- Aceitar apenas HTTPS e hosts oficiais explicitamente permitidos para Instagram.
- Rejeitar endereços IP, localhost, domínios internos e destinos não permitidos.
- Validar novamente cada destino após redirecionamentos; impedir SSRF e acesso a redes privadas.
- Não encaminhar cookies, credenciais, tokens ou sessão pessoal do Instagram.
- Não tentar acessar conteúdo privado, pedir login ou contornar bloqueios, paywalls, CAPTCHA ou controles técnicos.
- Validar o conteúdo obtido por assinatura/tipo real do arquivo, não apenas pela extensão ou pelo cabeçalho informado.
- Aplicar limite de bytes durante o download, além de timeout e limite de redirecionamentos.
- Reutilizar como referência inicial o limite de mídia configurado no projeto (`MAX_UPLOAD_MB=15`); confirmar na implementação se o mesmo limite será aplicado ao arquivo extraído e se será necessário um limite específico para downloads externos.
- A duração máxima do Reel e o limite de concorrência do extrator ainda precisam ser definidos com base em testes e capacidade operacional.
- Exigir vídeo com faixa de áudio válida. Se não houver áudio, rejeitar sem fallback silencioso.
- Não registrar URLs completas se contiverem parâmetros de rastreamento ou dados potencialmente sensíveis; não registrar conteúdo de credenciais.
- Remover arquivos temporários após processamento, erro, timeout ou cancelamento.

## 7. Erros esperados

| Situação | Comportamento esperado |
| --- | --- |
| URL ausente ou malformada | Informar como enviar um link compatível. |
| Domínio não permitido | Rejeitar sem iniciar extração. |
| Link não corresponde a Reel suportado | Informar que apenas Reels públicos são aceitos. |
| Conteúdo privado, removido ou indisponível | Rejeitar; não tentar autenticação nem contornar a restrição. |
| Extração bloqueada ou temporariamente indisponível | Informar falha temporária sem expor detalhes internos. |
| Arquivo excede o limite | Interromper o download e informar o limite aplicável. |
| Arquivo não é vídeo válido ou está corrompido | Rejeitar antes de criar o job de processamento. |
| Vídeo sem faixa de áudio válida | Rejeitar, sem gerar figurinha silenciosa. |
| Falha no pipeline ou na entrega | Informar falha sem afirmar sucesso prematuramente e preservar logs internos sem segredos. |

## 8. Segurança, privacidade e uso responsável

- A funcionalidade deve operar somente sobre conteúdo público acessível sem autenticação.
- A implementação deve respeitar os termos aplicáveis da plataforma e os direitos autorais e de imagem. O usuário deve ter autorização para reutilizar o conteúdo.
- Não armazenar credenciais do Instagram nem solicitar que participantes forneçam cookies ou sessões.
- O download deve ocorrer apenas após autorização do grupo e validação estrita da URL.
- Proteger contra SSRF, redirecionamentos maliciosos, arquivos excessivos, MIME spoofing, path traversal e consumo abusivo de CPU/rede.
- Usar nomes aleatórios e diretórios temporários isolados; nunca usar nomes de arquivo fornecidos pela URL como caminhos locais.
- Garantir limpeza de arquivos temporários mesmo quando a extração ou o processamento falhar.
- Manter tokens internos e segredos fora dos logs e das mensagens do WhatsApp.

## 9. Critérios de aceitação

A implementação futura será considerada apta para validação quando:

- [ ] Um Reel público compatível, enviado com `.make .sound` em grupo autorizado, é processado e entregue como figurinha sonora.
- [ ] A figurinha animada e o áudio são enviados juntos, no formato já validado pelo Gateway Baileys.
- [ ] Um vídeo público sem áudio é rejeitado, sem fallback para `.silent`.
- [ ] Um link privado, removido ou indisponível é rejeitado sem tentativa de autenticação ou bypass.
- [ ] URLs fora da allowlist, HTTP, IPs, localhost e destinos internos são rejeitados antes do download.
- [ ] Downloads acima do limite, lentos ou redirecionados excessivamente são interrompidos com segurança.
- [ ] Mensagens com link sem comando explícito não iniciam extração, chamadas à API ou jobs.
- [ ] Mensagens textuais com mais de um link elegível ou com múltiplas solicitações são rejeitadas sem iniciar processamento.
- [ ] O novo caminho de entrada por URL não altera o fluxo de mídia anexada nem os comandos já validados.
- [ ] Grupos não autorizados não iniciam extração nem chamadas à API.
- [ ] Erros não expõem detalhes internos, credenciais ou informações sensíveis.
- [ ] Arquivos temporários são removidos em sucesso e falha.
- [ ] Testes automatizados cobrem parsing/allowlist de URL, validação de arquivo, limites, timeouts, redirecionamentos, erros do extrator e integração com o intake.
- [ ] Os fluxos existentes de mídia enviada diretamente pelo WhatsApp continuam aprovados sem regressão.

## 10. Investigação técnica pendente

Antes de implementar, avaliar e registrar:

1. Ferramentas ou bibliotecas disponíveis para obter Reels públicos sem autenticação, incluindo manutenção, licença, dependências, compatibilidade com Node/Python e conformidade com as regras da plataforma.
2. Se a ferramenta escolhida consegue operar sem cookies, login, proxy de evasão ou mecanismos de bypass.
3. Formatos de URL realmente suportados e comportamento de redirecionamentos.
4. Melhor fronteira de isolamento do extrator e como limitar seus recursos.
5. Como encaminhar o arquivo extraído ao contrato atual sem duplicar validações ou criar um segundo pipeline.
6. Limites definitivos de tamanho, duração, timeout e concorrência.
7. Estratégia de testes automatizados sem depender de chamadas instáveis ao Instagram; testes reais devem ser controlados e separados da suíte padrão.

Nenhuma biblioteca, provedor ou técnica de extração está aprovada por esta especificação.

## 11. Compatibilidade e impacto

A feature deve ser aditiva. O Gateway terá dois caminhos lógicos de entrada: (1) o fluxo atual de mensagens com mídia anexada e comando na legenda; (2) o novo fluxo de mensagens textuais com URL de Reel e `.make .sound`. Ambos convergem para o intake autenticado e para o pipeline assíncrono existente. O fluxo atual de vídeo enviado diretamente pelo WhatsApp permanece inalterado. Não se prevê um segundo pipeline de processamento nem um novo endpoint público. Não há, nesta etapa documental, mudanças em código, dependências, Dockerfiles, Compose, variáveis de ambiente, CI/CD ou infraestrutura.

## 12. Definição de pronto da documentação

- [x] Escopo inicial limitado a Reels públicos do Instagram.
- [x] Comando definido como `.make .sound`.
- [x] Reutilização do pipeline existente documentada.
- [x] Responsabilidades, validações, erros, segurança e critérios de aceitação registrados.
- [x] Ferramenta de extração mantida em aberto até investigação técnica.
- [x] Feature identificada como planejada, não implementada.
