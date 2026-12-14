"""The credential helper: env rewriting and the redirect URI it tells Google."""

from __future__ import annotations

from pathlib import Path


def _script():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts" / "set_google_oauth.py"
    spec = importlib.util.spec_from_file_location("set_google_oauth", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_set_replaces_in_place_and_appends_missing():
    mod = _script()
    lines = ["A=1", "SPT_GOOGLE_CLIENT_ID=", "B=2"]
    assert mod._set(lines, "SPT_GOOGLE_CLIENT_ID", "abc.apps.googleusercontent.com") == [
        "A=1",
        "SPT_GOOGLE_CLIENT_ID=abc.apps.googleusercontent.com",
        "B=2",
    ]
    assert mod._set(lines, "SPT_GOOGLE_CLIENT_SECRET", "s3cret")[-1] == "SPT_GOOGLE_CLIENT_SECRET=s3cret"


def test_redirect_uri_comes_from_frontend_url_when_unset():
    mod = _script()
    lines = ["SPT_FRONTEND_URL=http://localhost:3100", "SPT_GOOGLE_REDIRECT_URI="]
    assert mod.redirect_uri_for(lines) == "http://localhost:3100/api/desk/auth/google/callback"


def test_redirect_uri_respects_an_explicit_value():
    mod = _script()
    lines = ["SPT_GOOGLE_REDIRECT_URI=https://desk.example/auth/google/callback"]
    assert mod.redirect_uri_for(lines) == "https://desk.example/auth/google/callback"


def test_main_writes_credentials_and_keeps_the_rest(tmp_path, monkeypatch):
    mod = _script()
    env = tmp_path / ".env"
    env.write_text(
        "# keep me\nSPT_GOOGLE_CLIENT_ID=\nSPT_GOOGLE_CLIENT_SECRET=\nLLM_ENABLED=1\n", encoding="utf-8"
    )
    monkeypatch.setattr(mod, "ENV_PATH", env)

    code = mod.main(
        [
            "--client-id",
            "1234567890-abcdef.apps.googleusercontent.com",
            "--client-secret",
            "GOCSPX-abcdefghijkl",
        ]
    )

    assert code == 0
    text = env.read_text(encoding="utf-8")
    assert "# keep me" in text
    assert "LLM_ENABLED=1" in text
    assert "SPT_GOOGLE_CLIENT_ID=1234567890-abcdef.apps.googleusercontent.com" in text
    assert "SPT_GOOGLE_CLIENT_SECRET=GOCSPX-abcdefghijkl" in text
    assert "SPT_GOOGLE_REDIRECT_URI=http://localhost:3100/api/desk/auth/google/callback" in text


def test_main_rejects_a_bad_client_id(tmp_path, monkeypatch, capsys):
    mod = _script()
    env = tmp_path / ".env"
    env.write_text("SPT_GOOGLE_CLIENT_ID=\n", encoding="utf-8")
    monkeypatch.setattr(mod, "ENV_PATH", env)

    code = mod.main(["--client-id", "not-a-client-id", "--client-secret", "GOCSPX-abcdefghijkl"])

    assert code == 2
    assert "does not look like a Web OAuth client ID" in capsys.readouterr().err
    assert env.read_text(encoding="utf-8") == "SPT_GOOGLE_CLIENT_ID=\n"
