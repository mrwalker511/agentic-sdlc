from sdlc.privacy import matches_private_path, redact, scan, scan_files

# Fake secrets are built at runtime so no real-looking token sits in the source.
GH = "ghp_" + "a1B2" * 9
AWS = "AKIA" + "ABCDEFGHIJKLMNOP"
KEY = "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----"


def test_scan_finds_kinds_and_lines_without_returning_secrets():
    text = f"ok\ntoken: {GH}\naws {AWS}\npassword = 'hunter2hunter2'\n{KEY}\n"
    kinds = {(f.kind, f.line) for f in scan(text)}
    assert ("github-token", 2) in kinds
    assert ("aws-access-key", 3) in kinds
    assert ("assignment", 4) in kinds
    assert ("private-key", 5) in kinds
    assert all(not hasattr(f, "value") for f in scan(text))


def test_redact_replaces_secrets_and_keeps_the_rest():
    text = f"use {GH} and api_key=supersecretvalue123 here"
    cleaned, count = redact(text)
    assert GH not in cleaned and "supersecretvalue123" not in cleaned
    assert "[REDACTED:github-token]" in cleaned
    assert "api_key=[REDACTED:assignment]" in cleaned
    assert cleaned.startswith("use ") and cleaned.endswith(" here")
    assert count == 2


def test_plain_text_is_untouched():
    text = "def slugify(text):\n    return text.lower()  # password reset flow\n"
    assert redact(text) == (text, 0)
    assert scan(text) == []


def test_private_path_globs():
    globs = ["**/.env*", "clients/**"]
    assert matches_private_path([".env"], globs) == ".env"
    assert matches_private_path(["./app/.env.local"], globs) == "./app/.env.local"
    assert matches_private_path(["clients/acme/report.py"], globs) == "clients/acme/report.py"
    assert matches_private_path(["src/app.py"], globs) is None


def test_scan_files_reads_only_existing_files(tmp_path):
    (tmp_path / "config.py").write_text(f"AWS = '{AWS}'\n")
    (tmp_path / "clean.py").write_text("x = 1\n")
    found = scan_files(tmp_path, ["config.py", "clean.py", "missing.py"])
    assert list(found) == ["config.py"]
    assert found["config.py"][0].kind == "aws-access-key"
