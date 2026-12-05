from dataclasses import dataclass


HELP_TEXT = (
    "Comandos do PySticker Bot:\\n"
    "• .make — cria figurinha; vídeo com áudio também envia o áudio separado.\\n"
    "• .make silent — cria figurinha sem enviar o áudio.\\n"
    "• .make sound — solicita o envio do áudio do vídeo.\\n"
    "• .make clean — remove o fundo de uma imagem antes de criar a figurinha.\\n"
    "• .help — mostra esta ajuda.\\n\\n"
    "Envie o comando na legenda da mídia ou responda à mensagem de imagem/vídeo."
)


@dataclass(frozen=True)
class MakeCommand:
    silent: bool = False
    remove_background: bool = False
    include_audio: bool = True


class CommandParseError(ValueError):
    pass


def parse_command(text: str) -> MakeCommand | str | None:
    normalized = " ".join((text or "").strip().lower().split())
    if normalized in {".help", "/help"}:
        return "help"
    if not normalized:
        return None
    parts = normalized.split()
    if parts[0] != ".make":
        return None
    if len(parts) == 1:
        return MakeCommand()
    if len(parts) != 2 or parts[1] not in {"silent", "sound", "clean"}:
        raise CommandParseError("Opção inválida. Use .make, .make silent, .make sound ou .make clean.")
    option = parts[1]
    if option == "silent":
        return MakeCommand(silent=True, include_audio=False)
    if option == "clean":
        return MakeCommand(remove_background=True)
    return MakeCommand(include_audio=True)
