from app.config import Settings


def test_supabase_settings_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example-project.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test_only")

    settings = Settings(_env_file=None)

    assert settings.supabase_url == "https://example-project.supabase.co"
    assert settings.supabase_secret_key == "sb_secret_test_only"


def test_supabase_settings_are_optional_until_storage_client_is_configured(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)

    settings = Settings(_env_file=None)

    assert settings.supabase_url == ""
    assert settings.supabase_secret_key == ""
