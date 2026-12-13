from tradingresearch.config import load_settings


def test_defaults_and_no_hardcoded_password(monkeypatch, tmp_path):
    for k in list(__import__("os").environ):
        if k.startswith("TR_"):
            monkeypatch.delenv(k)
    s = load_settings(tmp_path / "missing.env")
    assert s.db_password == ""
    assert s.db_port == 5432


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("TR_DB_HOST", "garage-server")
    monkeypatch.setenv("TR_DB_PASSWORD", "p@ss/word")
    s = load_settings()
    assert s.database_url.host == "garage-server"
    # special characters survive URL building
    assert s.database_url.password == "p@ss/word"


def test_url_override(monkeypatch):
    monkeypatch.setenv("TR_DATABASE_URL", "sqlite:///:memory:")
    assert load_settings().database_url == "sqlite:///:memory:"
