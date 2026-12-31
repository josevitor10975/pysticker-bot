# Feature 003 — Segmentação de imagens orientada por linguagem natural (Smart Selection)

**Status:** Planejada — especificação documental; nenhuma implementação iniciada.  
**Prioridade:** A definir.  
**Comando proposto:** `.make .select .clean - [instrução em linguagem natural]`  
**Entrada:** uma imagem anexada à mensagem do WhatsApp, com o comando na legenda.

## 1. Objetivo

Permitir que o participante descreva o objeto que deseja manter em uma figurinha. O PySticker Bot deverá interpretar a instrução em relação à imagem recebida, localizar o objeto solicitado, gerar uma máscara de segmentação e remover o restante da imagem.

A funcionalidade resolve um limite do comando atual `.make .clean`: a remoção automática convencional não recebe uma descrição do elemento que deve ser preservado. A Smart Selection acrescenta seleção orientada por linguagem natural sem substituir o comportamento já existente.

## 2. Escopo da primeira versão

### Incluído

- Uma imagem anexada a uma mensagem em grupo autorizado.
- Acionamento explícito pelo comando `.make .select .clean`.
- Uma instrução textual obrigatória, delimitada por colchetes e separada do comando por hífen.
- Interpretação da descrição em contexto com a imagem.
- Localização espacial do objeto solicitado por um componente de visão e linguagem com capacidade de grounding.
- Segmentação do objeto a partir da imagem original e de um prompt espacial.
- Aplicação da máscara, transparência do restante da imagem e geração de WebP estático.
- Reutilização do intake autenticado, do contexto de job, do Celery, Redis, Supabase Storage e entrega Baileys existentes.
- Erros controlados para instrução ausente ou inválida, objeto não localizado, ambiguidade, falha de inferência e falha de segmentação.

### Fora do escopo

- Selecionar ou segmentar objetos em vídeos.
- Selecionar vários objetos independentes ou produzir múltiplas figurinhas em uma solicitação.
- Edição generativa, preenchimento de áreas removidas ou reconstrução de partes ocultas.
- Remoção automática de objetos não solicitados por instruções adicionais complexas.
- Interface visual para desenhar caixas, pontos ou máscaras manualmente.
- Treinar modelos próprios ou manter infraestrutura de treinamento.
- Definir nesta etapa um fornecedor, modelo, runtime de inferência ou GPU específicos.
- Alterar o comportamento atual de `.make`, `.make .clean`, `.make .silent` ou `.make .sound`.

## 3. Experiência e sintaxe

O participante envia uma imagem com a seguinte legenda:

```text
.make .select .clean - [Recorta o poodle da imagem]
```

A interpretação da sintaxe é:

| Elemento | Responsabilidade |
| --- | --- |
| `.make` | Solicita a criação de uma figurinha. |
| `.select` | Ativa a seleção do objeto por descrição. |
| `.clean` | Solicita a remoção do fundo e a preservação do objeto selecionado. |
| `-` | Separa o comando da instrução. |
| `[ ... ]` | Contém a instrução em linguagem natural, obrigatória para esta operação. |

A ordem acima é a sintaxe canônica proposta. Combinações não previstas, opções repetidas, ausência de imagem ou instrução fora do formato deverão ser rejeitadas de forma controlada. A implementação deverá evitar que o novo parser altere a interpretação dos comandos existentes.

Exemplos adicionais:

```text
.make .select .clean - [Mantenha apenas a bicicleta vermelha]
.make .select .clean - [Recorte a pessoa que está usando uma camisa azul]
```

A instrução deve identificar um objeto ou uma instância visual de forma suficientemente específica. Se houver mais de um candidato plausível e a imagem não permitir determinar qual foi solicitado, o bot não deverá escolher arbitrariamente.

## 4. Fluxo funcional proposto

1. Baileys recebe a mensagem em um grupo autorizado e identifica a imagem e a legenda.
2. O Gateway reconhece a combinação `.make .select .clean`, extrai o conteúdo entre colchetes e valida a estrutura da instrução.
3. O Gateway encaminha a imagem e a instrução ao intake interno autenticado já existente, preservando os metadados necessários para responder ao chat de origem.
4. FastAPI valida a solicitação e registra a instrução no contexto/metadados do job, sem colocar a imagem binária no payload do Celery.
5. Celery inicia a tarefa de processamento específica para Smart Selection.
6. O componente de visão e linguagem recebe a imagem e a instrução, identifica o referente solicitado e retorna uma localização espacial estruturada.
7. Um adaptador Python valida a saída, verifica limites e coordenadas e converte o resultado para o formato de prompt exigido pelo segmentador.
8. O modelo de segmentação recebe a imagem original e o prompt espacial e produz uma máscara do objeto.
9. Python valida e aplica a máscara, preserva o objeto selecionado, torna o restante transparente e gera o WebP.
10. O resultado é armazenado no Supabase Storage e entregue pelo Gateway Baileys ao chat de origem, pelo fluxo atual de consulta e recuperação do job.

A inferência deve permanecer dentro do processamento assíncrono. O Gateway não deverá carregar modelos, executar inferência ou conhecer detalhes específicos dos provedores.

## 5. Arquitetura e responsabilidades

| Componente | Responsabilidade prevista |
| --- | --- |
| Gateway Node.js + Baileys | Reconhecer o comando, extrair/validar a instrução, receber a imagem e encaminhar mídia + metadados pelo intake existente. |
| FastAPI | Validar a solicitação, transportar a instrução no contexto do job e enfileirar o processamento. |
| Celery + Redis | Orquestrar a execução assíncrona e transportar referências/metadados, não os bytes da imagem. |
| Adaptador de grounding | Invocar o modelo de visão e linguagem, validar sua resposta e normalizar a localização espacial para um contrato interno estável. |
| Adaptador de segmentação | Converter a localização normalizada em prompt compatível com o segmentador e obter a máscara. |
| Worker Python | Orquestrar os adaptadores, validar a máscara, aplicar transparência e gerar WebP. |
| Supabase Storage | Armazenar a imagem de entrada e o resultado gerado, seguindo o padrão atual de objetos por job. |
| Gateway | Consultar o job e entregar o sticker ao chat original, sem conhecer os detalhes da inferência. |

### 5.1. Separação entre grounding e segmentação

São duas responsabilidades distintas:

- **Grounding (visão e linguagem):** interpretar a instrução junto com a imagem e localizar o objeto solicitado. Qwen-VL é um candidato, desde que a variante escolhida ofereça suporte confiável a grounding/localização estruturada.
- **Segmentação:** produzir uma máscara pixel a pixel para o objeto localizado. SAM 2 é um candidato; no fluxo proposto, recebe a imagem e prompts espaciais, não a instrução em linguagem natural diretamente.

A saída do primeiro componente alimenta o segundo. O adaptador Python faz a validação e a conversão entre os contratos dos modelos. A confiança declarada pelo modelo de grounding não deve ser tratada, isoladamente, como prova de que a localização ou a máscara está correta.

Nem toda variante de Qwen-VL oferece o mesmo formato ou capacidade de grounding. Se a variante avaliada não retornar localizações estruturadas de forma adequada, será necessário escolher outra variante ou avaliar um componente de grounding separado. Isso deverá ser decidido antes da implementação.

### 5.2. Estratégia inicial de prompt espacial

A primeira abordagem a avaliar será:

1. O modelo de grounding retorna uma bounding box para o objeto solicitado.
2. O adaptador valida e normaliza a caixa.
3. O segmentador recebe a imagem original e a bounding box.
4. O segmentador retorna a máscara correspondente.

Pontos positivos e negativos poderão ser adicionados em uma evolução posterior, caso os testes revelem dificuldade com objetos próximos, oclusões ou regiões visualmente semelhantes. Não é requisito inicial que o modelo de grounding produza todos esses pontos.

## 6. Contratos internos propostos

Os formatos abaixo são contratos conceituais entre componentes. Não representam APIs reais de Qwen-VL ou SAM 2; os adaptadores deverão converter esses dados para o formato exigido pelas versões efetivamente selecionadas.

### 6.1. Entrada do processamento

A tarefa deverá receber uma referência à imagem já armazenada e a instrução extraída pelo Gateway. Exemplo conceitual:

```json
{
  "job_id": "identificador-do-job",
  "input_object_id": "incoming/job-id/image.bin",
  "operation": "select_clean",
  "instruction": "Recorta o poodle da imagem"
}
```

A imagem não deverá ser serializada no payload da fila. A referência e os metadados seguem o padrão de processamento existente.

### 6.2. Resultado normalizado do grounding

O adaptador deverá produzir um objeto interno independente do fornecedor. Exemplo conceitual com coordenadas normalizadas entre 0 e 1000:

```json
{
  "target": "poodle",
  "status": "located",
  "box": [120, 80, 650, 720],
  "coordinate_space": "normalized_1000"
}
```

A convenção de coordenadas deverá ser definida e testada de forma inequívoca: ordem dos valores, origem no canto superior esquerdo, limites inclusivos/exclusivos, dimensões de referência e tratamento de rotação/orientação EXIF. O adaptador deverá converter a convenção do modelo escolhido para esse formato interno.

Estados como `not_found`, `ambiguous` e `invalid_result` deverão ser representados explicitamente, em vez de serem convertidos em uma caixa arbitrária.

### 6.3. Entrada do segmentador

O adaptador de segmentação deverá receber a imagem original e a localização validada. A conversão para pixels e para a API real do modelo será responsabilidade do adaptador. A interface interna deverá permitir substituir SAM 2 sem alterar o parser do Gateway ou o contrato de intake.

### 6.4. Saída da segmentação

A saída deverá conter uma máscara utilizável e metadados mínimos de validação. A implementação deverá definir dimensões, tipo de dados, orientação e associação da máscara à imagem de entrada. Máscaras vazias, incompatíveis com as dimensões ou inválidas deverão ser rejeitadas.

## 7. Regras e validações

- O grupo deve estar em `AUTHORIZED_GROUPS`; a política atual de autorização continua sendo default-deny.
- A imagem deve ser anexada à mensagem que contém o comando.
- A instrução entre colchetes é obrigatória, não pode ser vazia e deve respeitar limites de tamanho a definir na implementação.
- A sintaxe deve conter o separador `-` e exatamente um bloco de instrução delimitado por colchetes.
- O Gateway deverá rejeitar combinações incompatíveis e preservar integralmente o comportamento dos comandos existentes.
- A localização retornada pelo modelo deverá ser validada quanto a estrutura, valores numéricos, limites, dimensões e sistema de coordenadas.
- Caixas fora da imagem, degeneradas ou inválidas não deverão chegar ao segmentador.
- O resultado deverá ser associado ao mesmo job e à mesma imagem usados na inferência.
- A máscara deverá corresponder às dimensões e à orientação normalizada da imagem de entrada.
- A aplicação da máscara não deverá modificar a imagem original armazenada.
- Falhas de grounding ou segmentação não deverão gerar uma figurinha usando silenciosamente o resultado de `.make .clean`.
- O comando convencional `.make .clean` continuará executando sua remoção automática atual, sem depender dos modelos da Smart Selection.

## 8. Tratamento de erros

| Situação | Comportamento esperado |
| --- | --- |
| Comando sem imagem anexada | Informar que a operação exige uma imagem. |
| Instrução ausente ou vazia | Rejeitar e apresentar a sintaxe esperada. |
| Colchetes ou separador inválidos | Rejeitar sem criar job de inferência. |
| Instrução acima do limite | Rejeitar com mensagem controlada. |
| Objeto não localizado | Informar que não foi possível localizar o objeto descrito. |
| Mais de um candidato plausível | Informar ambiguidade; não selecionar arbitrariamente. |
| Resposta de grounding inválida | Interromper antes de chamar o segmentador. |
| Bounding box fora dos limites | Rejeitar ou normalizar somente quando a transformação for segura e definida. |
| Máscara vazia ou inválida | Interromper sem produzir sticker incorreto. |
| Timeout ou indisponibilidade do modelo | Informar falha temporária sem expor detalhes internos. |
| Falha ao gerar ou armazenar WebP | Informar falha sem afirmar sucesso prematuramente. |

Mensagens ao participante devem ser claras e não expor prompts internos, respostas brutas dos modelos, caminhos de arquivos, tokens ou detalhes da infraestrutura.

## 9. Segurança, privacidade e limites operacionais

- A inferência só poderá começar depois da autorização do grupo e da validação do comando.
- Aplicar limites de tamanho e dimensões da imagem antes de executar inferência.
- Aplicar timeout, limite de concorrência e limites de consumo de memória/VRAM aos componentes de inferência.
- Não executar modelos nem carregar pesos dentro do processo do Gateway.
- Não registrar conteúdo integral de imagens ou instruções em logs de produção sem necessidade operacional justificada.
- Não expor credenciais dos provedores de inferência nos logs ou nas mensagens do WhatsApp.
- Validar e limitar a saída estruturada do modelo antes de utilizá-la.
- Isolar dependências e runtimes dos modelos do pipeline principal sempre que viável.
- Definir política de retenção e limpeza dos artefatos intermediários, respeitando o ciclo de vida atual dos jobs.
- Avaliar licença, origem dos pesos, requisitos de hardware, dependências, superfície de ataque e custo operacional antes de aprovar qualquer modelo ou provedor.

## 10. Critérios de aceitação

A implementação futura será considerada apta para validação quando:

- [ ] O comando canônico com imagem e instrução válida cria uma solicitação Smart Selection.
- [ ] O Gateway extrai a instrução corretamente e a encaminha sem alterar os comandos existentes.
- [ ] A instrução chega ao worker associada ao job correto.
- [ ] O componente de grounding localiza o objeto solicitado e retorna uma estrutura espacial válida.
- [ ] O adaptador converte a localização para o formato do segmentador sem ambiguidade de coordenadas.
- [ ] O segmentador gera uma máscara compatível com a imagem de entrada.
- [ ] O WebP final preserva o objeto solicitado e torna o restante transparente.
- [ ] Instrução ausente, objeto não localizado, ambiguidade e respostas inválidas produzem erros controlados.
- [ ] A falha da Smart Selection não aciona fallback silencioso para `.make .clean`.
- [ ] O comando `.make .clean` continua funcionando como antes.
- [ ] Os grupos não autorizados não iniciam inferência nem chamadas ao backend.
- [ ] O processamento permanece assíncrono e a entrega ocorre pelo fluxo Baileys existente.
- [ ] Testes automatizados cobrem parsing, validação de instrução, normalização de coordenadas, saídas inválidas, falhas dos adaptadores e regressão dos comandos atuais.
- [ ] Um conjunto de imagens de avaliação cobre objetos isolados, múltiplos objetos semelhantes, objetos parcialmente ocluídos, fundos complexos e elementos com contornos finos (por exemplo, pelos).
- [ ] Os modelos avaliados atendem aos requisitos de qualidade, latência, memória/VRAM, licença e operação definidos para o ambiente de implantação.

## 11. Investigação técnica pendente

Antes de implementar, avaliar e registrar:

1. Variantes de Qwen-VL que ofereçam grounding/localização estruturada compatível com a necessidade.
2. Se SAM 2 atende à qualidade esperada e quais prompts espaciais funcionam melhor para os tipos de imagem do projeto.
3. Alternativas de grounding e segmentação caso os candidatos não atendam aos critérios.
4. Contratos reais de entrada e saída dos modelos e estratégia de versionamento dos adaptadores.
5. Conversão de coordenadas, orientação EXIF, redimensionamento e correspondência entre imagem e máscara.
6. Requisitos de GPU/VRAM, possibilidade de inferência em CPU, latência e concorrência.
7. Local de execução dos modelos e isolamento em relação aos serviços atuais.
8. Licenças, distribuição dos pesos, dependências e manutenção dos projetos escolhidos.
9. Estratégia de avaliação com imagens representativas e critérios mensuráveis de qualidade.
10. Limites de tamanho, dimensões, timeout e consumo por job.

Nenhum modelo, provedor, runtime ou requisito de hardware está aprovado por esta especificação.

### 11.1. Direção técnica preliminar para a POC

**Registro de decisão — 31/12/2026**

A investigação inicial apontou uma combinação coerente para uma prova de conceito isolada:

| Camada | Candidato inicial | Papel |
| --- | --- | --- |
| Grounding / visão e linguagem | Qwen3-VL-8B-Instruct | Interpretar a instrução com a imagem e retornar a localização do objeto. |
| Segmentação | SAM 2.1 Hiera Small | Receber a imagem e a bounding box validada e produzir a máscara. |
| Runtime de inferência | PyTorch | Executar os modelos no ambiente de inferência. |
| Hospedagem experimental | RunPod Serverless | Hospedar a inferência fora dos serviços atuais, atrás de uma API HTTP privada. |
| Orquestração | Celery existente | Disparar e acompanhar o processamento assíncrono sem carregar modelos no Gateway. |

Qwen3-VL-8B-Instruct é o primeiro candidato a avaliar porque oferece capacidades de percepção espacial e grounding 2D compatíveis com a etapa de localização. Seu uso deverá ser validado na prática: a capacidade declarada pelo modelo não garante que toda resposta contenha uma caixa correta ou utilizável. A saída deverá ser validada pelo adaptador, sem confiar cegamente em texto ou coordenadas geradas.

SAM 2.1 Hiera Small é o primeiro candidato para a segmentação por oferecer um ponto inicial menor para medir qualidade, latência e consumo. A seleção não impede comparar outras variantes Hiera caso a qualidade da máscara não seja suficiente.

A combinação acima é uma **hipótese de POC**, não uma decisão de produção. Nenhuma dependência de modelo deve ser adicionada ao projeto principal nesta fase, e nenhum serviço de produção deve ser alterado antes da avaliação isolada.

#### Protocolo mínimo de avaliação

Antes de integrar a POC ao pipeline, preparar um conjunto representativo de aproximadamente 50 imagens, incluindo:

- objetos isolados e fáceis de identificar;
- múltiplas instâncias ou objetos visualmente semelhantes;
- objetos parcialmente ocluídos;
- fundos complexos;
- contornos finos, pelos e regiões com detalhes delicados.

Registrar, no mínimo:

- acerto do grounding e qualidade da bounding box;
- capacidade de distinguir instâncias semelhantes;
- qualidade da máscara final e preservação do objeto;
- comportamento em casos não localizados ou ambíguos;
- latência por etapa e latência total;
- consumo de memória/VRAM e custo estimado por processamento.

A POC deverá exercitar os adaptadores e os contratos normalizados descritos nesta especificação. Os resultados do benchmark determinarão se os candidatos devem ser mantidos, substituídos ou comparados com alternativas. A aprovação para produção exigirá uma decisão posterior, baseada em evidências de qualidade, custo, latência, licença e operação.

---

## 12. Compatibilidade e impacto

A Smart Selection deverá ser aditiva. O novo comando será reconhecido no Gateway e utilizará o intake interno autenticado e a infraestrutura assíncrona já existentes. O fluxo de inferência será executado no worker Python ou em componentes auxiliares isolados, sem transferir responsabilidades de IA para o Gateway.

O comando `.make .clean` permanece inalterado e não deverá chamar grounding ou segmentação orientada por linguagem natural. Os demais comandos e o contrato atual de entrega de stickers também permanecem inalterados.

Não se prevê, nesta etapa, um endpoint público novo, um segundo sistema de filas ou uma alteração no fluxo atual de mídia. A necessidade de novos campos internos no intake/job deverá ser confirmada durante o desenho técnico, preservando compatibilidade com os consumidores existentes.

## 13. Definição de pronto da documentação

- [x] Objetivo e escopo inicial documentados.
- [x] Sintaxe proposta do comando documentada.
- [x] Separação entre grounding e segmentação documentada.
- [x] Fluxo funcional e responsabilidades por componente registrados.
- [x] Contratos conceituais de entrada, grounding e segmentação registrados.
- [x] Regras, erros, segurança e critérios de aceitação registrados.
- [x] Qwen-VL e SAM 2 identificados como candidatos, não como escolhas definitivas.
- [x] Feature identificada como planejada, sem implementação.
