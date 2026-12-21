"""The provider wrapper, with stand ins for the SDK clients. No network."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import anthropic
import openai
import pytest
from pydantic import BaseModel

from ai import llm


class Reply(BaseModel):
    text: str


MODELS = {"fast": "small", "smart": "large"}
ASKED = ("the system prompt", [{"role": "user", "content": "Hello"}], Reply)


@pytest.fixture
def env(monkeypatch):
    """Only the variables a test sets, never the ones in .env."""
    monkeypatch.setattr(llm, "load_dotenv", lambda: None)
    for name in ("LLM_PROVIDER", "LLM_MODEL_FAST", "LLM_MODEL_SMART"):
        monkeypatch.delenv(name, raising=False)
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    return lambda **values: [monkeypatch.setenv(k, v) for k, v in values.items()]


def client(kind: str, reply=None, error=None):
    """An SDK client that keeps what it was sent and gives one reply or error."""
    sent = {}

    def parse(**kwargs):
        sent.update(kwargs)
        if error:
            raise error
        return reply

    name = "messages" if kind == "anthropic" else "responses"
    return SimpleNamespace(**{name: SimpleNamespace(parse=parse)}), sent


def test_anthropic_gets_the_schema_and_a_cached_system_prompt():
    reply = SimpleNamespace(stop_reason="end_turn", parsed_output=Reply(text="Hi"))
    fake, sent = client("anthropic", reply)
    model = llm.AnthropicLLM(MODELS, fake)
    assert model.ask(*ASKED).text == "Hi"
    assert sent["model"] == "small" and sent["output_format"] is Reply
    assert sent["system"][0]["cache_control"] == {"type": "ephemeral"}
    model.ask(*ASKED, smart=True)
    assert sent["model"] == "large"


def test_openai_gets_the_same_request_in_its_own_words():
    fake, sent = client("openai", SimpleNamespace(output_parsed=Reply(text="Hi")))
    assert llm.OpenAILLM(MODELS, fake).ask(*ASKED).text == "Hi"
    assert sent["model"] == "small" and sent["text_format"] is Reply
    assert sent["instructions"] == "the system prompt" and sent["input"] == ASKED[1]


def test_a_refusal_is_a_calm_error():
    fake, _ = client("anthropic", SimpleNamespace(stop_reason="refusal", parsed_output=None))
    with pytest.raises(llm.LLMError, match="declined"):
        llm.AnthropicLLM(MODELS, fake).ask(*ASKED)
    fake, _ = client("openai", SimpleNamespace(output_parsed=None))
    with pytest.raises(llm.LLMError, match="no usable answer"):
        llm.OpenAILLM(MODELS, fake).ask(*ASKED)


@pytest.mark.parametrize("sdk", [anthropic, openai], ids=["anthropic", "openai"])
@pytest.mark.parametrize(
    ("name", "status", "words"),
    [("AuthenticationError", 401, "API key"), ("RateLimitError", 429, "busy"),
     ("BadRequestError", 400, "400")],
)  # fmt: skip
def test_provider_errors_are_explained_without_their_text(sdk, name, status, words):
    response = MagicMock(status_code=status)
    error = getattr(sdk, name)("secret detail", response=response, body=None)
    kind = "anthropic" if sdk is anthropic else "openai"
    model = (llm.AnthropicLLM if sdk is anthropic else llm.OpenAILLM)(
        MODELS, client(kind, error=error)[0]
    )
    with pytest.raises(llm.LLMError, match=words) as raised:
        model.ask(*ASKED)
    assert "secret detail" not in str(raised.value)


def test_the_environment_picks_the_provider(env):
    env(ANTHROPIC_API_KEY="test-key")
    assert llm.from_env().models == llm.DEFAULT_MODELS
    env(LLM_PROVIDER="OpenAI", OPENAI_API_KEY="k", LLM_MODEL_FAST="a", LLM_MODEL_SMART="b")
    model = llm.from_env()
    assert isinstance(model, llm.OpenAILLM) and model.models == {"fast": "a", "smart": "b"}


@pytest.mark.parametrize(
    ("values", "words"),
    [
        ({}, "ANTHROPIC_API_KEY"),
        ({"LLM_PROVIDER": "openai"}, "OPENAI_API_KEY"),
        ({"LLM_PROVIDER": "other"}, "LLM_PROVIDER"),
        ({"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "k"}, "LLM_MODEL_FAST"),
        ({"ANTHROPIC_API_KEY": "k", "LLM_MODEL_SMART": "<a strong model>"}, "LLM_MODEL_SMART"),
    ],
)
def test_a_missing_setting_is_named(env, values, words):
    env(**values)
    with pytest.raises(llm.NoKey, match=words):
        llm.from_env()
