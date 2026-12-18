import pytest

from app.commands.parser import CommandParseError, MakeCommand, parse_command


def test_make_defaults_to_static_image_without_audio():
    assert parse_command(".make") == MakeCommand(
        silent=False, remove_background=False, include_audio=False
    )


def test_make_silent_is_canonical_and_disables_audio():
    assert parse_command(".make .silent") == MakeCommand(
        silent=True, include_audio=False
    )


def test_make_sound_explicitly_enables_audio():
    assert parse_command(".make .sound") == MakeCommand(include_audio=True)


def test_make_clean_enables_background_removal():
    assert parse_command(".make .clean") == MakeCommand(remove_background=True)


@pytest.mark.parametrize("command", [".make silent", ".make sound", ".make clean"])
def test_legacy_option_syntax_is_rejected(command):
    with pytest.raises(CommandParseError):
        parse_command(command)


@pytest.mark.parametrize(
    "command",
    [".make .silent .sound", ".make .clean .silent", ".make fast", ".make."],
)
def test_unknown_or_combined_options_are_rejected(command):
    with pytest.raises(CommandParseError):
        parse_command(command)


def test_help_command():
    assert parse_command(".help") == "help"


def test_unknown_command_is_ignored():
    assert parse_command("hello") is None
