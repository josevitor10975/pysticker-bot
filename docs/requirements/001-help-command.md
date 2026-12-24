# Requisito — Comando de ajuda do Gateway WhatsApp

**Status:** Implementado; menção nativa aguardando validação manual  
**Escopo:** Gateway Node.js + Baileys  
**Acesso:** exclusivamente em grupos presentes em `AUTHORIZED_GROUPS`

## 1. Objetivo

Permitir que participantes de grupos autorizados consultem os comandos disponíveis no PySticker Bot enviando `.help` como mensagem textual no WhatsApp.

O comando é independente do pipeline de processamento de mídia: não exige anexo, não cria job e não chama a API Python.

## 2. Sintaxe

```text
.help
```

O comando deve ser reconhecido como mensagem textual cujo conteúdo, após normalização de espaços nas extremidades, corresponda exatamente a `.help`, sem diferenciar maiúsculas e minúsculas.

Não reconhecer `.help` como legenda de mídia, comando citado/respondido, parte de texto maior ou prefixo de outro comando. Mensagens como `.help agora` não são comandos válidos.

## 3. Regras de autorização e contexto

- O comando só pode produzir resposta em chats de grupo cujo JID esteja presente em `AUTHORIZED_GROUPS`.
- A allowlist deve ser verificada antes de qualquer resposta.
- Lista `AUTHORIZED_GROUPS` vazia mantém a política default deny: nenhum grupo pode usar o comando.
- Conversas privadas (DMs), grupos não autorizados, mensagens da própria conta e eventos de histórico (`append`) não devem receber resposta.
- O comando não altera a política de autorização nem amplia o acesso ao bot.

## 4. Resposta funcional

Ao receber `.help` válido em grupo autorizado, o Gateway deve enviar uma mensagem textual ao mesmo grupo. Quando o username do remetente estiver disponível e puder ser associado com segurança ao JID/LID de origem, a resposta também deve incluir uma menção nativa a esse participante. A mensagem contém:

- Uma identificação breve do PySticker Bot.
- A lista de comandos disponíveis.
- O tipo de mídia esperado e o resultado de cada comando.
- A indicação de que os comandos de criação devem acompanhar a mídia na legenda.

Conteúdo mínimo:

| Comando | Entrada | Resultado |
| --- | --- | --- |
| `.make` | Imagem | Figurinha WebP estática. |
| `.make .clean` | Imagem | Figurinha WebP estática com remoção de fundo. |
| `.make .silent` | Vídeo MP4 | Figurinha WebP animada sem áudio. |
| `.make .sound` | Vídeo MP4 com faixa de áudio válida | Figurinha sonora, com sticker e áudio na mesma mensagem. |
| `.help` | Mensagem textual em grupo autorizado | Exibe esta ajuda. |

A resposta deve ser curta, legível no WhatsApp e não deve prometer funcionalidades ainda não implementadas, como processamento por resposta/citação ou download de Reels.

## 5. Restrições técnicas

- O reconhecimento e a resposta devem ocorrer inteiramente no Gateway Node.js.
- Não baixar mídia, chamar `POST /internal/v1/media`, consultar jobs, acessar Celery/Redis ou interagir com Supabase.
- Não criar `job_id` nem contexto de processamento.
- Não responder a mensagens de grupos não autorizados ou DMs.
- Não responder a eventos de histórico nem às mensagens enviadas pela própria conta.
- Erros no envio da resposta devem ser registrados sem expor tokens, credenciais ou conteúdo sensível.

## 6. Critérios de aceitação

1. `.help` em grupo autorizado envia a ajuda ao mesmo grupo.
2. A mensagem de ajuda lista os quatro comandos de mídia com entrada e resultado corretos.
3. `.help` em grupo não autorizado não gera resposta.
4. `.help` em DM não gera resposta.
5. `.help` enviado pela própria conta ou recebido como evento de histórico não gera resposta.
6. `.help` na legenda de mídia não é interpretado como comando de ajuda nem autoriza processamento de mídia.
7. Textos maiores, como `.help agora`, não são reconhecidos.
8. A execução não faz download de mídia, chamada HTTP à API Python ou criação de job Celery.
9. Os testes automatizados cobrem o reconhecimento, casos negativos, `participantUsername`, prioridade da mensagem sobre o cache, resolução por JID/LID e fallback sem menção.
10. A resposta real é validada em sessão WhatsApp conectada ao Gateway, incluindo a menção nativa quando o username estiver disponível.

## 7. Evidências de implementação e validação

**Resultado: PASS — comando `.help` implementado e envio real confirmado.**

- **Implementação:** `gateway/src/messages.js` contém o template da central de ajuda; `gateway/src/media.js` reconhece o comando textual isolado; `gateway/src/whatsapp.js` verifica o grupo autorizado e envia a resposta diretamente pelo socket Baileys.
- **Testes automatizados:** `gateway/test/media.test.js` cobre mensagens simples, mensagens estendidas e wrappers efêmeros, além de rejeitar textos maiores, mensagens citadas, legendas de mídia e conteúdo vazio. O job de testes do Gateway no GitHub Actions foi concluído com sucesso na validação desta implementação.
- **Validação manual:** em 22/12/2026, o comando `.help` foi enviado em um grupo autorizado por uma sessão real do WhatsApp. A central apareceu no próprio grupo com o título, descrição, quatro comandos e instruções de uso.
- **Log observado:** nível `info`, mensagem `Central de ajuda enviada.`, com `chatId` e `messageId` registrados. O envio foi concluído sem erro visível.

A evidência manual confirma o envio e a apresentação da central no grupo. Ela não substitui testes específicos de todos os cenários de autorização e eventos de histórico.

## 8. Implementação da menção ao solicitante

**Status:** Implementada no Gateway; validação manual pendente.

- A resolução prioriza `message.key.participantUsername`, quando válido, pois esse campo acompanha a própria mensagem recebida e não depende de eventos anteriores.
- Se `participantUsername` estiver ausente ou inválido, o Gateway consulta a cache em memória alimentada por `contacts.update`. Se ainda não houver correspondência, tenta uma consulta ativa best-effort com `socket.fetchUsernames(senderId)` do Baileys 7.2.4, usando o identificador individual principal (LID quando fornecido pelo evento).
- A cache aceita atualizações explícitas, remoções e atualizações parciais; não é persistida e é reconstruída durante a execução do Gateway. Uma consulta ativa bem-sucedida também alimenta a cache.
- Na consulta à cache, a resolução considera o JID/LID do participante e o identificador alternativo da mensagem (`participantAlt`) quando fornecido pelo Baileys.
- A resposta utiliza `mentions: [senderId]` e o texto `@username`, formando uma menção nativa vinculada ao remetente original.
- Se a consulta ativa retornar username nulo, não encontrar o identificador solicitado, não estiver disponível ou falhar, o comando continua funcionando e envia a ajuda sem menção. Os diagnósticos distinguem `found`, `not_found`, `no_match`, `invalid_username`, `unavailable` e `error`, sem registrar username ou identificadores.
- O `pushName` não é tratado como username.
- Nenhuma menção é criada para o JID do grupo ou para outro participante.

**Testes automatizados adicionados:** username direto da mensagem sem cache, prioridade sobre valores antigos em cache, fallback para cache, consulta ativa pelo identificador principal, username encontrado/nulo, resultado sem correspondência, exceção, ausência de identificador válido, validação de usernames e fallback sem menção. Todos os resultados de menção mantêm o identificador do remetente original.

**Validação manual:** pendente. O comportamento real da menção deve ser confirmado em grupo WhatsApp conectado ao Gateway antes de registrar PASS para esta evolução.

## 9. Fora de escopo

- Comandos de ajuda personalizados por usuário.
- Ajuda em conversas privadas.
- Comandos enviados como resposta/citação.
- Cadastro de usuários ou alteração de `AUTHORIZED_GROUPS` pelo WhatsApp.
- Processamento de mídia ou criação de jobs.
- Documentação de funcionalidades planejadas como se já estivessem disponíveis.
