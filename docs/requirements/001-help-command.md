# Requisito — Comando de ajuda do Gateway WhatsApp

**Status:** Especificação aprovada para implementação  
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

Ao receber `.help` válido em grupo autorizado, o Gateway deve enviar uma mensagem textual ao mesmo grupo com:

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
9. Os testes automatizados cobrem o reconhecimento, a autorização e os casos negativos.
10. A resposta real é validada em sessão WhatsApp conectada ao Gateway.

## 7. Fora de escopo

- Comandos de ajuda personalizados por usuário.
- Ajuda em conversas privadas.
- Comandos enviados como resposta/citação.
- Cadastro de usuários ou alteração de `AUTHORIZED_GROUPS` pelo WhatsApp.
- Processamento de mídia ou criação de jobs.
- Documentação de funcionalidades planejadas como se já estivessem disponíveis.
