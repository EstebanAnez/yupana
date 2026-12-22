"""The provider wrapper, with stand ins for the SDK clients. No network."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import anthropic
import openai
import pytest
from pydantic import BaseModel

import settings
from ai import llm


class Reply(BaseModel):
    text: str


MODELS = {"fast": "small", "smart": "large"}
ASKED = ("the system prompt", [{"role": "user", "content": "Hello"}], Reply)


@pytest.fixture
def env(monkeypatch):
    """Only the variables a test sets, never the ones in .env or Streamlit secrets (conftest)."""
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


def test_both_providers_report_tokens_the_same_way():
    """Anthropic counts cached input apart, OpenAI inside the input."""
    used = SimpleNamespace(
        input_tokens=100, cache_read_input_tokens=900, cache_creation_input_tokens=0,
        output_tokens=5,
    )  # fmt: skip
    reply = SimpleNamespace(
        stop_reason="end_turn", parsed_output=Reply(text="Hi"), model="m", usage=used
    )
    claude = llm.AnthropicLLM(MODELS, client("anthropic", reply)[0])
    used = SimpleNamespace(
        input_tokens=1000, input_tokens_details=SimpleNamespace(cached_tokens=900), output_tokens=5
    )
    reply = SimpleNamespace(output_parsed=Reply(text="Hi"), model="m", usage=used)
    gpt = llm.OpenAILLM(MODELS, client("openai", reply)[0])
    for model in (claude, gpt):
        model.ask(*ASKED)
        assert model.usage == [llm.Tokens("m", 100, 900, 5)]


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


def test_streamlit_secrets_win_over_the_environment(env, monkeypatch):
    env(LLM_PROVIDER="openai", OPENAI_API_KEY="k", LLM_MODEL_FAST="a", LLM_MODEL_SMART="b")
    secrets = {"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "from secrets"}
    monkeypatch.setattr(settings, "_streamlit_secrets", lambda: secrets)
    assert isinstance(llm.from_env(), llm.AnthropicLLM)


def test_a_secrets_table_is_not_read_as_a_setting(monkeypatch):
    secrets = {"gcp_service_account": {"type": "service_account"}, "X": " value "}
    monkeypatch.setattr(settings, "_streamlit_secrets", lambda: secrets)
    assert settings.get("X") == "value"
    assert settings.table("gcp_service_account") == {"type": "service_account"}
    assert settings.table("X") is None and settings.get("gcp_service_account") == ""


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


# -------------------------------------------------------------------- time and cost per answer


def gpt(new=100, cached=900, output=5, name="gpt-5.4-mini-2026-03-17"):
    used = SimpleNamespace(input_tokens=new + cached,
                           input_tokens_details=SimpleNamespace(cached_tokens=cached),
                           output_tokens=output)  # fmt: skip
    reply = SimpleNamespace(output_parsed=Reply(text="Hi"), model=name, usage=used)
    return llm.OpenAILLM(MODELS, client("openai", reply)[0])


def test_a_meter_keeps_only_its_own_calls_and_prices_them_from_settings():
    model = gpt()
    model.ask(*ASKED)  # an earlier call of the same model: not this answer's
    meter = llm.Meter(model)
    meter.ask(*ASKED)
    meter.ask(*ASKED)
    spent = meter.spent(2.4)
    assert spent.model == "gpt-5.4-mini" and spent.tokens == 2 * (100 + 900 + 5)
    per_call = (100 * settings.GPT_5_4_MINI_INPUT_USD_PER_M
                + 900 * settings.GPT_5_4_MINI_CACHED_INPUT_USD_PER_M
                + 5 * settings.GPT_5_4_MINI_OUTPUT_USD_PER_M) / 1e6  # fmt: skip
    assert spent.usd == pytest.approx(2 * per_call) and len(model.usage) == 3


def test_an_unconfirmed_price_shows_no_cost(monkeypatch):
    spent = llm.Meter(gpt(name="claude-haiku-5-5"))
    spent.ask(*ASKED)
    assert spent.spent(1.0).usd is None, "no price in settings: never guessed"
    monkeypatch.setitem(settings.PRICES_USD_PER_M, "gpt-5.4-mini", (0.75, None, 4.5))
    meter = llm.Meter(gpt())
    meter.ask(*ASKED)
    assert meter.spent(1.0).usd is None, "a price set to None is not guessed either"


def test_a_model_that_reports_nothing_spends_nothing_shown():
    meter = llm.Meter(llm.FakeLLM(lambda *_: Reply(text="Hi")))
    meter.ask(*ASKED)
    assert meter.spent(0.5) is None


def test_the_line_reads_seconds_model_tokens_and_cost():
    from ui import text

    line = text.spent(llm.Spent(2.43, "gpt-5.4-mini", 3120, 0.00112))
    assert line == "2.4 s · gpt-5.4-mini · 3,120 tokens · $0.0011"
    assert text.spent(llm.Spent(2.0, "claude-haiku-5-5", 900, None)) == (
        "2.0 s · claude-haiku-5-5 · 900 tokens"
    )
    assert [text.cents(v) for v in (0.25, 0.012, 0.0011, 0)] == ["$0.25", "$0.012", "$0.0011", "$0"]
