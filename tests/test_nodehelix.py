import asyncio
import os
import time

import fake_server
import llm
import pytest
from click.testing import CliRunner
from llm.cli import cli

MODEL = "nodehelix/deepseek-v4.1-flash"
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
)


@pytest.fixture
def server(monkeypatch, tmp_path):
    server = fake_server.start()
    monkeypatch.setenv("LLM_USER_PATH", str(tmp_path))
    monkeypatch.setenv("NODEHELIX_BASE_URL", server.url)
    monkeypatch.setenv("NODEHELIX_API_KEY", fake_server.API_KEY)
    yield server
    server.shutdown()
    server.server_close()


def run(*args):
    return CliRunner().invoke(cli, args)


def paths(server):
    return [path.removeprefix("/api/v1") for path, _ in server.requests]


def weather(city: str) -> str:
    "Get the weather"
    return f"Sunny in {city}"


def test_lists_only_chat_models_and_caches_them(server):
    for _ in range(2):
        result = run("models", "-q", "nodehelix")
        assert result.output.splitlines() == [
            "NodeHelix: nodehelix/deepseek-v4.1-flash",
            "NodeHelix: nodehelix/glm-5.4",
        ]
    assert paths(server) == ["/models"]


def test_old_cache_is_updated(server, tmp_path):
    run("models")
    old = time.time() - 3601
    os.utime(tmp_path / "nodehelix_models.json", (old, old))
    server.models.append("glm-6")
    assert "nodehelix/glm-6" in run("models").output


def test_old_cache_survives_an_outage(server, tmp_path):
    run("models")
    old = time.time() - 3601
    os.utime(tmp_path / "nodehelix_models.json", (old, old))
    server.models = None
    for _ in range(2):
        assert MODEL in run("models").output
    assert paths(server) == ["/models"] * 2


def test_outage_without_cache_does_not_break_llm(server):
    server.models = None
    result = run("models")
    assert result.exit_code == 0
    assert "OpenAI" in result.output
    assert "Could not load the NodeHelix models" in result.output


def test_damaged_cache_is_replaced(server, tmp_path):
    (tmp_path / "nodehelix_models.json").write_text("{")
    assert MODEL in run("models").output


def test_no_key_means_no_request(server, monkeypatch):
    monkeypatch.delenv("NODEHELIX_API_KEY")
    assert "nodehelix" not in run("models").output
    assert server.requests == []


def test_refresh(server):
    run("models")
    server.models = ["glm-5.4", "glm-6"]
    result = run("nodehelix", "refresh")
    assert result.output.splitlines() == [
        "Added nodehelix/glm-6",
        "Removed nodehelix/deepseek-v4.1-flash",
    ]
    assert run("nodehelix", "refresh").output == "No changes\n"
    server.models = None
    assert run("nodehelix", "refresh").exit_code == 1


@pytest.mark.parametrize("extra", [[], ["--no-stream"]])
def test_prompt(server, extra):
    result = run("-m", MODEL, "hi", "-o", "max_tokens", "9", *extra)
    assert result.output == "Hello from NodeHelix\n"
    _, body = server.requests[-1]
    assert body["model"] == "deepseek-v4.1-flash"
    assert body["max_tokens"] == 9


def test_saved_key(server, monkeypatch):
    monkeypatch.delenv("NODEHELIX_API_KEY")
    run("keys", "set", "nodehelix", "--value", fake_server.API_KEY)
    assert run("-m", MODEL, "hi").output == "Hello from NodeHelix\n"


def test_streams_and_counts_tokens(server):
    response = llm.get_model(MODEL).prompt("hi")
    assert list(response) == ["Hello", " from", " NodeHelix"]
    assert (response.usage().input, response.usage().output) == (8, 5)


def test_async(server):
    async def main():
        return await llm.get_async_model(MODEL).prompt("hi").text()

    assert asyncio.run(main()) == "Hello from NodeHelix"


@pytest.mark.parametrize("stream", [True, False])
def test_tools(server, stream):
    chain = llm.get_model(MODEL).chain("weather?", tools=[weather], stream=stream)
    assert chain.text() == "Hello from NodeHelix"
    sent = server.requests[-1][1]["messages"][-1]
    assert sent["role"] == "tool"
    assert sent["tool_call_id"] == "call_1"
    assert sent["content"] == "Sunny in Jakarta"


def test_image_input(server, tmp_path):
    (tmp_path / "a.png").write_bytes(PNG)
    result = run("-m", MODEL, "what is this", "-a", str(tmp_path / "a.png"))
    assert result.output == "Hello from NodeHelix\n"
    content = server.requests[-1][1]["messages"][-1]["content"]
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_bad_key(server, monkeypatch):
    monkeypatch.setenv("NODEHELIX_API_KEY", "wrong")
    result = run("-m", MODEL, "hi")
    assert result.exit_code == 1
    assert "Invalid or revoked API key" in result.output
    assert paths(server).count("/chat/completions") == 1


def test_async_error(server):
    async def main():
        return await llm.get_async_model(MODEL).prompt("no balance").text()

    with pytest.raises(llm.ModelError, match="Insufficient balance"):
        asyncio.run(main())


@pytest.mark.parametrize(
    "prompt,message",
    [
        ("no balance", "Insufficient balance (HTTP 402)"),
        ("invalid", "body.messages: Field required (HTTP 422)"),
        ("odd error", "400"),
        ("stream error", "The model is not available right now"),
    ],
)
def test_errors(server, prompt, message):
    result = run("-m", MODEL, prompt)
    assert result.exit_code == 1
    assert message in result.output
