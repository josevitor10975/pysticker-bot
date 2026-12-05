import pytest

from app.commands.parser import (
    CommandParseError, MakeCommand, parse_command,
)


def test_make_defaults_to_audio():
    assert parse_command(".make") == MakeCommand()


def test_make_silent_disables_audio():
    assert parse_command(".make silent") == MakeCommand(
        silent=True, include_audio=False
    )


def test_make_sound_explicitly_keeps_audio():
    assert parse_command(".make sound") == MakeCommand(include_audio=True)


def test_make_clean_enables_background_removal():
    assert parse_command(".make clean") == MakeCommand(remove_background=True)


def test_help_command():
    assert parse_command(".help") == "help"


def test_unknown_command_is_ignored():
    assert parse_command("hello") is None


def test_invalid_make_option_raises():
    with pytest.raises(CommandParseError):
        parse_command(".make fast")
