from dataclasses import dataclass


HELP_TEXT = (
    "Comandos do PySticker Bot:\n"
    "• .make — cria figurinha estática a partir de uma imagem.\n"
    "• .make .silent — cria figurinha animada sem áudio a partir de um vídeo.\n"
    "• .make .sound — cria figurinha sonora a partir de um vídeo com áudio.\n"
    "• .make .clean — remove o fundo de uma imagem antes de criar a figurinha.\n"
    "• .help — mostra esta ajuda.\n\n"
    "Envie o comando na legenda da mídia ou responda à mensagem de imagem/vídeo."
)


@dataclass(frozen=True)
class MakeCommand:
    silent: bool = False
    remove_background: bool = False
    include_audio: bool = False


class CommandParseError(ValueError):
    pass


def parse_command(text: str) -> MakeCommand | str | None:
    normalized = " ".join((text or "").strip().lower().split())
    if normalized in {".help", "/help"}:
        return "help"
    if not normalized:
        return None

    parts = normalized.split()
    if not parts[0].startswith(".make"):
        return None
    if parts[0] != ".make":
        raise CommandParseError(
            "Opção inválida. Use .make, .make .silent, .make .sound ou .make .clean."
        )
    if len(parts) == 1:
        return MakeCommand()

    if len(parts) != 2 or parts[1] not in {".silent", ".sound", ".clean"}:
        raise CommandParseError(
            "Opção inválida. Use .make, .make .silent, .make .sound ou .make .clean."
        )

    option = parts[1]
    if option == ".silent":
        return MakeCommand(silent=True, include_audio=False)
    if option == ".clean":
        return MakeCommand(remove_background=True)
    return MakeCommand(include_audio=True)
