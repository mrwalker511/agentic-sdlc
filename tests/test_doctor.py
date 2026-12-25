import httpx

from sdlc.config import Settings
from sdlc.doctor import PLACEHOLDER, check_gateway, check_litellm_config, check_tools, ping_models


def client_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_gateway_lists_missing_models():
    def handler(request):
        return httpx.Response(200, json={"data": [{"id": "local-code"}]})

    checks = check_gateway(Settings(), client_for(handler))
    by_name = {c.name: c.ok for c in checks}
    assert by_name["gateway reachable"] is True
    assert by_name["gateway serves local-code"] is True
    assert by_name["gateway serves frontier"] is False


def test_gateway_down_is_one_clear_failure():
    def handler(request):
        raise httpx.ConnectError("refused")

    checks = check_gateway(Settings(), client_for(handler))
    assert len(checks) == 1 and not checks[0].ok
    assert "Start LiteLLM" in checks[0].detail


def test_ping_reports_each_model():
    def handler(request):
        model = request.read().decode()
        status = 500 if "frontier" in model else 200
        return httpx.Response(status, json={"choices": [{"message": {"content": "OK"}}]})

    results = {c.name: c.ok for c in ping_models(Settings(), client_for(handler))}
    assert results == {"frontier answers": False, "local-code answers": True}


def test_litellm_placeholder_is_flagged(tmp_path):
    path = tmp_path / "litellm.yaml"
    path.write_text(f"model: vertex_ai/{PLACEHOLDER}\n")
    assert not check_litellm_config(path).ok
    path.write_text("model: vertex_ai/gemini-something\n")
    assert check_litellm_config(path).ok
    assert not check_litellm_config(tmp_path / "missing.yaml").ok


def test_tools_check_names_the_executor():
    settings = Settings()
    settings.executor.command = ["definitely-not-installed-xyz", "{prompt}"]
    checks = check_tools(settings, need_gh=True)
    names = [c.name for c in checks]
    assert "definitely-not-installed-xyz on PATH" in names and "gh on PATH" in names
    assert not next(c for c in checks if c.name.startswith("definitely")).ok
