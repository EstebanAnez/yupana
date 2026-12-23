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


def test_gpt_5_4_is_asked_at_temperature_0_and_other_models_get_their_defaults():
    """Less randomness where the model documents it: GPT-5.4 takes a temperature only with
    reasoning effort none. Claude models refuse a temperature other than the default."""
    fake, sent = client("openai", SimpleNamespace(output_parsed=Reply(text="Hi")))
    llm.OpenAILLM({"fast": "gpt-5.4-mini", "smart": "gpt-5.4"}, fake).ask(*ASKED)
    assert sent["temperature"] == 0 and sent["reasoning"] == {"effort": "none"}
    assert "seed" not in sent, "the Responses API has no seed, so none is sent"
    fake, sent = client("openai", SimpleNamespace(output_parsed=Reply(text="Hi")))
    llm.OpenAILLM(MODELS, fake).ask(*ASKED)
    assert "temperature" not in sent and "reasoning" not in sent
    reply = SimpleNamespace(stop_reason="end_turn", parsed_output=Reply(text="Hi"))
    fake, sent = client("anthropic", reply)
    llm.AnthropicLLM({"fast": "claude-haiku-5-5", "smart": "claude-sonnet-5-5"}, fake).ask(*ASKED)
    assert "temperature" not in sent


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


def test_the_line_names_cached_tokens_since_they_cost_less():
    """Two answers of about the same size can cost 4 times apart: the line says why."""
    from ui import text

    line = text.spent(llm.Spent(3.9, "gpt-5.4-mini", 11229, 0.0021, cached=9984))
    assert line == "3.9 s · gpt-5.4-mini · 11,229 tokens (9,984 cached) · $0.0021"


def test_a_call_that_fails_after_it_was_billed_still_counts():
    """The reply came back with tokens but could not be used: it was billed, so it is shown."""
    used = SimpleNamespace(input_tokens=5000, input_tokens_details=SimpleNamespace(cached_tokens=0),
                           output_tokens=300)  # fmt: skip
    reply = SimpleNamespace(output_parsed=None, model="gpt-5.4-mini-2026-03-17", usage=used)
    meter = llm.Meter(llm.OpenAILLM(MODELS, client("openai", reply)[0]))
    with pytest.raises(llm.LLMError):
        meter.ask(*ASKED)
    spent = meter.spent(1.0)
    assert spent.tokens == 5300 and spent.usd is not None


def test_a_call_that_never_reached_the_model_adds_nothing():
    error = openai.RateLimitError("busy", response=MagicMock(status_code=429), body=None)
    meter = llm.Meter(llm.OpenAILLM(MODELS, client("openai", error=error)[0]))
    with pytest.raises(llm.LLMError):
        meter.ask(*ASKED)
    assert meter.spent(1.0) is None


def test_an_empty_value_counts_as_not_set(monkeypatch):
    """As the secrets example says: a pasted name with no value falls back to .env, then the
    default, so a half filled paste never reads as a broken setting."""
    monkeypatch.setattr(settings, "_streamlit_secrets", lambda: {"LLM_PROVIDER": " "})
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert settings.get("LLM_PROVIDER", "anthropic") == "openai"
    monkeypatch.setenv("LLM_PROVIDER", "")
    assert settings.get("LLM_PROVIDER", "anthropic") == "anthropic"


def test_a_cost_keeps_two_significant_figures_when_rounding_crosses_a_power_of_ten():
    from ui import text

    values = (0.000999, 0.0999, 0.00995, 0.00112, 1.234, 1e-9)
    assert [text.cents(v) for v in values] == [
        "$0.0010", "$0.10", "$0.010", "$0.0011", "$1.20", "under $0.0001",
    ]  # fmt: skip


@pytest.mark.parametrize("sdk", [anthropic, openai], ids=["anthropic", "openai"])
def test_a_timeout_is_explained_as_slow_not_as_offline(sdk):
    error = sdk.APITimeoutError(request=MagicMock())  # the request it gave up on
    kind = "anthropic" if sdk is anthropic else "openai"
    model = (llm.AnthropicLLM if sdk is anthropic else llm.OpenAILLM)(
        MODELS, client(kind, error=error)[0]
    )
    with pytest.raises(llm.LLMError, match="took too long"):
        model.ask(*ASKED)


def test_the_pages_load_without_the_provider_sdks():
    """Importing anthropic and openai took 4 of the 16 seconds of a cold start; they load on the
    first call to a model now, so the pages and the tour never wait for them."""
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    modules = sorted(f"ui.{p.stem}" for p in (root / "ui").glob("*.py") if p.stem != "__init__")
    code = (f"import sys; import {', '.join(modules)}, ai.agent, ai.brief, ai.llm; "
            "print(sorted({'anthropic', 'openai'} & set(sys.modules)))")  # fmt: skip
    found = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True)
    assert found.returncode == 0, found.stderr
    assert found.stdout.strip() == "[]"
