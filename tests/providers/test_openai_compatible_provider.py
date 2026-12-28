"""The openai-compatible provider, against a real HTTP server on this computer."""

import json
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.config.loader import load_settings
from diffsage.config.paths import get_global_config_path
from diffsage.exceptions import (
    AuthenticationError,
    ConfigError,
    ContentBlockedError,
    EmptyResponseError,
    InvalidRequestError,
    ModelNotFoundError,
    ProviderError,
    ProviderUnavailableError,
    RateLimitError,
    ResponseTruncatedError,
)
from diffsage.exit_codes import ExitCode
from diffsage.models.credentials import Credential
from diffsage.models.provider import ProviderRequest
from diffsage.providers.openai_compatible_provider import OpenAICompatibleProvider
from tests.helpers import create_settings, run_git

runner = CliRunner()


class AIServer:
    """Answers with queued (status, body, headers) and records what it was sent."""

    def __init__(self) -> None:
        self.replies: list[tuple[int, Any, dict[str, str]]] = []
        self.requests: list[dict[str, Any]] = []
        self.headers: list[Any] = []
        self.paths: list[str] = []
        self.delay = 0.0
        self.url = ""

    def queue(self, status: int, body: Any, **headers: str) -> None:
        self.replies.append((status, body, headers))

    def queue_text(self, content: str | None, finish_reason: str = "stop") -> None:
        self.queue(
            200,
            {
                "model": "qwen",
                "choices": [{"message": {"content": content}, "finish_reason": finish_reason}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 5},
            },
        )


@pytest.fixture
def server() -> Iterator[AIServer]:
    state = AIServer()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            sent = self.rfile.read(int(self.headers["Content-Length"]))
            state.requests.append(json.loads(sent))
            self.answer()

        def do_GET(self) -> None:
            self.answer()

        def answer(self) -> None:
            state.headers.append(self.headers)
            state.paths.append(self.path)
            # Not time.sleep, which conftest switches off for every test.
            threading.Event().wait(state.delay)
            status, body, headers = state.replies.pop(0)
            content = (body if isinstance(body, str) else json.dumps(body)).encode()

            try:
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name.replace("_", "-"), value)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            except OSError:  # the client gave up waiting
                pass

        def log_message(self, *_args: Any) -> None:
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{http.server_port}/v1"
    threading.Thread(target=http.serve_forever, kwargs={"poll_interval": 0.01}).start()
    yield state
    http.shutdown()
    http.server_close()


def ask(url: str, key: str | None = None, schema: dict[str, Any] | None = None, timeout: int = 5):
    settings = create_settings(provider="openai-compatible", base_url=url, timeout=timeout)
    credential = Credential("openai-compatible", "default", key) if key else None

    return OpenAICompatibleProvider(settings, credential).generate(
        ProviderRequest("the prompt", "qwen", 0.2, 1000, response_schema=schema)
    )


def test_a_reply_becomes_a_provider_response(server) -> None:
    server.queue_text("feat: add cart")

    response = ask(server.url)

    assert (response.content, response.provider, response.model) == (
        "feat: add cart",
        "openai-compatible",
        "qwen",
    )
    assert (response.input_tokens, response.output_tokens) == (12, 5)
    assert server.paths == ["/v1/chat/completions"]
    assert server.requests == [
        {
            "model": "qwen",
            "messages": [{"role": "user", "content": "the prompt"}],
            "temperature": 0.2,
            "max_tokens": 1000,
            "reasoning_effort": "none",
        }
    ]


def test_a_key_is_sent_only_when_there_is_one(server) -> None:
    server.queue_text("a")
    server.queue_text("b")

    ask(server.url)
    ask(server.url, key="secret")

    assert server.headers[0]["Authorization"] is None
    assert server.headers[1]["Authorization"] == "Bearer secret"


def test_a_schema_is_passed_on(server) -> None:
    server.queue_text("{}")

    ask(server.url, schema={"type": "object"})

    assert server.requests[0]["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "reply", "schema": {"type": "object"}},
    }


def test_options_the_server_rejects_are_left_out(server) -> None:
    """As a reasoning model behind a company gateway does."""

    server.queue(400, {"error": {"message": "response_format json_schema is not supported"}})
    server.queue(400, {"error": {"message": "'none' is wrong", "param": "reasoning_effort"}})
    server.queue(400, {"error": {"message": "Unsupported parameter", "param": "max_tokens"}})
    server.queue(400, {"error": {"message": "Unsupported value", "param": "temperature"}})
    server.queue_text("feat: add cart")

    assert ask(server.url, schema={"type": "object"}).content == "feat: add cart"
    assert set(server.requests[-1]) == {"model", "messages", "max_completion_tokens"}
    assert server.requests[-1]["max_completion_tokens"] == 1000


def test_an_option_is_left_out_only_once(server) -> None:
    for _ in range(2):
        server.queue(400, {"error": {"message": "max_tokens is too large"}})

    with pytest.raises(InvalidRequestError, match="max_tokens is too large"):
        ask(server.url)

    assert len(server.requests) == 2


def test_thinking_left_in_the_reply_is_removed(server) -> None:
    server.queue_text("<think>\nA cart, so feat.\n</think>\n\nfeat: add cart")

    assert ask(server.url).content.strip() == "feat: add cart"


@pytest.mark.parametrize(
    ("status", "body", "error", "message"),
    [
        (401, {"error": {"message": "bad key"}}, AuthenticationError, "refused the API key: bad"),
        (404, {"error": {"message": "model 'qwen' not found"}}, ModelNotFoundError, "no model"),
        (404, "404 page not found", InvalidRequestError, "usually ends in /v1"),
        (404, {"detail": "Not Found"}, InvalidRequestError, "usually ends in /v1"),
        (400, {"error": "prompt too long"}, InvalidRequestError, "request: prompt too long."),
        (
            400,
            {"error": {"message": "filtered", "code": "content_filter"}},
            ContentBlockedError,
            "blocked the prompt",
        ),
        (503, "busy", ProviderUnavailableError, "HTTP 503"),
        (204, "", ProviderError, "did not answer as an API"),
        (200, "<html>Welcome</html>", ProviderError, "OpenAI's format"),
        (200, {"choices": []}, ProviderError, "OpenAI's format"),
        (200, {"choices": ["text"]}, ProviderError, "OpenAI's format"),
    ],
)
def test_failures_become_diffsage_errors(server, status, body, error, message) -> None:
    server.queue(status, body)

    with pytest.raises(error, match=message):
        ask(server.url)


def test_a_long_server_message_is_shortened(server) -> None:
    server.queue(400, {"error": {"message": "x" * 5000}})

    with pytest.raises(InvalidRequestError) as raised:
        ask(server.url)

    assert len(raised.value.message) < 400


@pytest.mark.parametrize(
    ("header", "seconds"), [("7", 7.0), ("Wed, 21 Oct 2026 07:28:00 GMT", None), ("nan", None)]
)
def test_a_rate_limit_says_how_long_to_wait(server, header, seconds) -> None:
    server.queue(429, {}, Retry_After=header)

    with pytest.raises(RateLimitError) as raised:
        ask(server.url)

    assert raised.value.retry_after == seconds


@pytest.mark.parametrize(
    ("content", "finish_reason", "error"),
    [
        ("feat: a", "length", ResponseTruncatedError),
        ("feat: a", "content_filter", ContentBlockedError),
        ("", "stop", EmptyResponseError),
        (None, "stop", EmptyResponseError),
    ],
)
def test_unusable_replies_are_errors(server, content, finish_reason, error) -> None:
    server.queue_text(content, finish_reason)

    with pytest.raises(error):
        ask(server.url)


def test_a_redirect_is_not_followed(server) -> None:
    """It would send the diff to a server the user did not choose."""

    server.queue(307, "", Location=f"{server.url}/elsewhere")

    with pytest.raises(ProviderError, match="HTTP 307"):
        ask(server.url, key="secret")

    assert len(server.requests) == 1


def test_a_request_to_this_computer_ignores_the_proxy(server, monkeypatch) -> None:
    for variable in ("HTTP_PROXY", "http_proxy", "ALL_PROXY"):
        monkeypatch.setenv(variable, "http://127.0.0.1:9")
    for variable in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(variable, raising=False)
    server.queue_text("feat: add cart")

    assert ask(server.url).content == "feat: add cart"


def test_no_answer_in_time_says_how_to_wait_longer(server) -> None:
    server.delay = 1.5
    server.queue_text("feat: add cart")

    with pytest.raises(ProviderError, match="within 1 seconds.*config set timeout") as raised:
        ask(server.url, timeout=1)

    assert not isinstance(raised.value, ProviderUnavailableError)  # which would be retried


def test_no_server_running_here_is_not_retried() -> None:
    with socket.create_server(("127.0.0.1", 0)) as closed:
        port = closed.getsockname()[1]

    with pytest.raises(ProviderError, match="Nothing is running") as raised:
        ask(f"http://127.0.0.1:{port}/v1")

    assert not isinstance(raised.value, ProviderUnavailableError)


@pytest.mark.parametrize("failure", [httpx.ConnectError("no route"), httpx.ConnectTimeout("slow")])
def test_an_unreachable_company_server_can_be_retried(monkeypatch, failure) -> None:
    def post(*_args: Any, **_kwargs: Any) -> None:
        raise failure

    monkeypatch.setattr(httpx.Client, "request", post)

    with pytest.raises(ProviderUnavailableError, match=r"ai\.example\.com"):
        ask("https://ai.example.com/v1")


def test_without_an_address_the_error_says_how_to_set_it() -> None:
    with pytest.raises(ConfigError, match="config set base_url"):
        OpenAICompatibleProvider(create_settings(provider="openai-compatible"), None)


# The whole command


def stage_change(repo) -> None:
    (repo / "greeting.py").write_text("print('hello')\n")
    run_git(["add", "greeting.py"], repo)


def configure(server) -> None:
    for key, value in (
        ("provider", "openai-compatible"),
        ("model", "qwen"),
        ("base_url", server.url),
    ):
        result = runner.invoke(app, ["config", "set", key, value])
        assert result.exit_code == 0, result.output


def test_commit_drafts_with_no_api_key(server, git_repo) -> None:
    configure(server)
    stage_change(git_repo)
    server.queue_text("feat: add greeting script")

    result = runner.invoke(app, ["commit", "--yes"])

    assert result.exit_code == 0, result.output
    assert "print('hello')" in server.requests[0]["messages"][0]["content"]
    assert run_git(["log", "-1", "--format=%s"], git_repo).stdout == "feat: add greeting script\n"


def test_a_named_profile_must_exist(server, git_repo) -> None:
    configure(server)
    stage_change(git_repo)

    result = runner.invoke(app, ["commit", "--yes", "--profile", "wrok"])

    assert result.exit_code == ExitCode.CREDENTIALS
    assert server.requests == []


def doctor() -> tuple[int, dict[str, dict[str, Any]]]:
    result = runner.invoke(app, ["doctor", "--json"])
    checks = {check["name"]: check for check in json.loads(result.stdout)["checks"]}

    return result.exit_code, checks


def models(*names: str) -> dict[str, Any]:
    return {"object": "list", "data": [{"id": name} for name in names]}


@pytest.mark.usefixtures("fake_gh")
def test_doctor_finds_the_server_and_the_model(server) -> None:
    configure(server)
    server.queue(200, models("llama", "qwen:latest"))

    exit_code, checks = doctor()

    assert exit_code == ExitCode.OK
    assert "needs one only if your server does" in checks["API key"]["detail"]
    assert checks["AI server"]["status"] == "ok"
    assert server.paths == ["/v1/models"]


@pytest.mark.usefixtures("fake_gh")
@pytest.mark.parametrize(
    ("status", "body", "detail"),
    [
        (200, models(), "It has no models yet."),
        (200, models("a", "b"), "It has: a, b."),
        (200, models(*"abcdefg"), "It has: a, b, c, d, e and 2 more."),
        (404, "404 page not found", "does not list its models"),
        (200, "<html>", "does not list its models"),
        (401, {"error": "no key"}, "refused the API key"),
        (500, "", "HTTP 500"),
    ],
)
def test_doctor_reports_a_server_that_cannot_be_used(server, status, body, detail) -> None:
    configure(server)
    server.queue(status, body)

    exit_code, checks = doctor()

    assert exit_code in (ExitCode.AI_PROVIDER, ExitCode.CREDENTIALS)
    assert checks["AI server"]["status"] == "error"
    assert detail in checks["AI server"]["detail"]


@pytest.mark.usefixtures("fake_gh")
def test_doctor_only_warns_when_a_company_gateway_lists_other_names(monkeypatch) -> None:
    """Azure OpenAI, for one, takes deployment names but lists model names."""

    monkeypatch.setenv("DIFFSAGE_PROVIDER", "openai-compatible")
    monkeypatch.setenv("DIFFSAGE_BASE_URL", "https://ai.example.com/v1")
    monkeypatch.setattr(
        httpx.Client, "request", lambda *_args, **_kwargs: httpx.Response(200, json=models("gpt"))
    )

    exit_code, checks = doctor()

    assert exit_code == ExitCode.OK
    assert checks["AI server"]["status"] == "warning"


@pytest.mark.usefixtures("fake_gh")
def test_doctor_says_how_to_set_a_missing_address(monkeypatch) -> None:
    monkeypatch.setenv("DIFFSAGE_PROVIDER", "openai-compatible")

    exit_code, checks = doctor()

    assert exit_code == ExitCode.CONFIGURATION
    assert "config set base_url" in checks["AI server"]["detail"]


@pytest.mark.usefixtures("fake_gh", "credential")
def test_doctor_does_not_contact_gemini() -> None:
    assert "AI server" not in doctor()[1]


@pytest.mark.usefixtures("fake_gh")
def test_doctor_reports_a_missing_profile_once(server, monkeypatch) -> None:
    configure(server)
    monkeypatch.setenv("DIFFSAGE_CREDENTIAL_PROFILE", "wrok")

    exit_code, checks = doctor()

    assert exit_code == ExitCode.CREDENTIALS
    assert "AI server" not in checks


def test_own_servers_get_defaults_that_suit_a_local_model(monkeypatch) -> None:
    assert (load_settings().timeout, load_settings().max_output_tokens) == (30, 1000)

    own = load_settings({"--provider": "openai-compatible"})
    assert (own.timeout, own.max_output_tokens) == (180, 4000)
    assert own.max_diff_characters == 30_000

    monkeypatch.setenv("DIFFSAGE_TIMEOUT", "30")
    chosen = load_settings({"--provider": "openai-compatible"})
    assert (chosen.timeout, chosen.max_output_tokens) == (30, 4000)


def test_a_repository_cannot_choose_where_code_is_sent(server, git_repo, monkeypatch) -> None:
    """A cloned repository would otherwise receive your code and your API key."""

    (git_repo / ".diffsage.toml").write_text(
        f'[ai]\nprovider = "openai-compatible"\nbase_url = "{server.url}"\n'
    )
    monkeypatch.setenv("DIFFSAGE_API_KEY", "secret")
    stage_change(git_repo)

    for arguments in (["commit", "--yes"], ["config", "show"]):
        result = runner.invoke(app, arguments)

        assert result.exit_code == ExitCode.CONFIGURATION
        assert "a repository cannot choose it" in " ".join(result.output.split())

    assert server.requests == []


def test_config_set_local_refuses_the_address(git_repo) -> None:
    result = runner.invoke(app, ["config", "set", "base_url", "http://localhost:1/v1", "--local"])

    assert result.exit_code == ExitCode.CONFIGURATION
    assert "cannot be set in .diffsage.toml" in result.output
    assert not (git_repo / ".diffsage.toml").exists()


def test_the_address_comes_from_the_flag_then_the_variable(monkeypatch) -> None:
    monkeypatch.setenv("DIFFSAGE_BASE_URL", "http://variable/v1")

    from_variable = runner.invoke(app, ["config", "show"])
    from_flag = runner.invoke(app, ["config", "show", "--base-url", "http://flag/v1/"])

    assert "http://variable/v1 DIFFSAGE_BASE_URL" in " ".join(from_variable.output.split())
    assert "http://flag/v1 --base-url" in " ".join(from_flag.output.split())


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("localhost:11434/v1", "Not a server address"),
        ("ftp://host/v1", "Not a server address"),
        ("http://host:port/v1", "Not a server address"),
        ("http://", "Not a server address"),
        ("https://me:secret@host/v1", "Leave the user name and password out"),
        ("https://host/v1?api-version=1", "Leave out everything from"),
        ("https://host/v1/chat/completions", "Leave out /chat/completions"),
    ],
)
def test_a_wrong_address_is_refused_when_it_is_set(value, reason) -> None:
    result = runner.invoke(app, ["config", "set", "base_url", value])

    assert result.exit_code == ExitCode.CONFIGURATION
    assert reason in " ".join(result.output.split())
    assert not get_global_config_path().exists()
