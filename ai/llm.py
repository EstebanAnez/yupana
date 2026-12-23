"""The only place that talks to an LLM. The provider and models come from settings.py: Streamlit
secrets on Community Cloud, .env or environment variables on a laptop.

Every call asks for one structured reply: a Pydantic model that the provider fills in.
"""

import re
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple, Protocol

from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:  # the SDKs load on the first call: importing them took 4 s of every cold start
    import anthropic
    import openai

import settings

MAX_TOKENS = 16_000  # thinking counts too, so a low limit would cut answers off
TIMEOUT = 90  # seconds
# Less randomness, where a model takes it. OpenAI documents temperature for GPT-5.4 and GPT-5.2
# only with reasoning effort "none" (their default), and the Responses API has no seed. Claude
# models from 4.7 on refuse a temperature other than the default, so Anthropic calls send none.
STEADY_OPENAI = ("gpt-5.4", "gpt-5.2")


def steady(model: str) -> dict:
    """The sampling settings sent with an OpenAI call to this model: temperature 0, or nothing."""
    if model.startswith(STEADY_OPENAI):
        return {"temperature": 0, "reasoning": {"effort": "none"}}
    return {}


DEFAULT_MODELS = {"fast": "claude-haiku-5-5", "smart": "claude-sonnet-5-5"}


class LLMError(Exception):
    """The LLM gave no usable reply. The message can be shown to a user."""


class NoKey(LLMError):
    """No provider is set up on this computer."""


class Tokens(NamedTuple):
    """What one call used. The evaluation estimates its cost from this."""

    model: str
    new: int  # input that was not in the provider's cache
    cached: int
    output: int


class _Last(threading.local):
    """What the latest call of this thread used. A Meter reads it right after its own call, so two
    visitors asking at once never see each other's tokens."""

    tokens: Tokens | None = None


@dataclass(frozen=True)
class Spent:
    """The line under an answer: how long it took, which model, how many tokens, what it cost."""

    seconds: float
    model: str
    tokens: int
    usd: float | None  # None when the model's price is not in settings.py, or is None there
    cached: int = 0  # input tokens read from the provider's cache, billed at a lower price


def model_name(reply_model: str) -> str:
    """A reply names the dated version of a model: gpt-5.4-mini-2026-03-17 is gpt-5.4-mini."""
    return re.sub(r"-20\d\d-?\d\d-?\d\d$", "", reply_model)


def price(used: list[Tokens]) -> float | None:
    """USD at the prices in settings.py, or None if any call's model has no confirmed price."""
    total = 0.0
    for call in used:
        prices = settings.PRICES_USD_PER_M.get(model_name(call.model))
        if prices is None or None in prices:
            return None
        amounts = zip((call.new, call.cached, call.output), prices, strict=True)
        total += sum(tokens * per_million / 1e6 for tokens, per_million in amounts)
    return total


class Meter:
    """Wraps a model for one answer and keeps the tokens of its own calls only."""

    def __init__(self, model: "LLM"):
        self.model, self.used = model, []

    def __getattr__(self, name):
        return getattr(self.model, name)

    def ask(self, system, messages, schema, smart=False):
        last = getattr(self.model, "last", None)
        if last is not None:
            last.tokens = None
        try:
            return self.model.ask(system, messages, schema, smart)
        finally:  # a reply that came back unusable was still billed, so it counts too
            if last is not None and last.tokens is not None:
                self.used.append(last.tokens)

    def spent(self, seconds: float) -> Spent | None:
        """None when no call reported its use, such as a stand-in model in tests."""
        if not self.used:
            return None
        tokens = sum(t.new + t.cached + t.output for t in self.used)
        cached = sum(t.cached for t in self.used)
        return Spent(seconds, model_name(self.used[-1].model), tokens, price(self.used), cached)


class LLM(Protocol):
    def ask(
        self, system: str, messages: list[dict], schema: type[BaseModel], smart: bool = False
    ) -> BaseModel: ...


class AnthropicLLM:
    def __init__(self, models: dict[str, str], client: "anthropic.Anthropic | None" = None):
        import anthropic

        self.models = models
        self.client = client or anthropic.Anthropic(timeout=TIMEOUT)
        self.usage: list[Tokens] = []
        self.last = _Last()

    def ask(self, system, messages, schema, smart=False):
        import anthropic

        try:
            reply = self.client.messages.parse(
                model=self.models["smart" if smart else "fast"],
                max_tokens=MAX_TOKENS,
                # The system prompt is long and stays the same, so it is cached between questions.
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=messages,
                output_format=schema,
            )
        except (anthropic.AnthropicError, ValidationError) as error:
            raise _explain(error) from error
        if used := getattr(reply, "usage", None):
            cached = used.cache_read_input_tokens or 0
            new = used.input_tokens + (used.cache_creation_input_tokens or 0)
            self.usage.append(Tokens(reply.model, new, cached, used.output_tokens))
            self.last.tokens = self.usage[-1]
        if reply.stop_reason == "refusal":
            raise LLMError("The AI model declined this request. Try asking it another way.")
        if reply.parsed_output is None:
            raise LLMError("The AI model gave no usable answer. Try again.")
        return reply.parsed_output


class OpenAILLM:
    def __init__(self, models: dict[str, str], client: "openai.OpenAI | None" = None):
        import openai

        self.models = models
        self.client = client or openai.OpenAI(timeout=TIMEOUT)
        self.usage: list[Tokens] = []
        self.last = _Last()

    def ask(self, system, messages, schema, smart=False):
        import openai

        try:
            reply = self.client.responses.parse(
                model=self.models["smart" if smart else "fast"],
                max_output_tokens=MAX_TOKENS,
                instructions=system,
                input=messages,
                text_format=schema,
                **steady(self.models["smart" if smart else "fast"]),
            )
        except (openai.OpenAIError, ValidationError) as error:
            raise _explain(error) from error
        if used := getattr(reply, "usage", None):
            cached = used.input_tokens_details.cached_tokens
            new = used.input_tokens - cached
            self.usage.append(Tokens(reply.model, new, cached, used.output_tokens))
            self.last.tokens = self.usage[-1]
        if reply.output_parsed is None:
            raise LLMError("The AI model gave no usable answer. Try asking it another way.")
        return reply.output_parsed


class FakeLLM:
    """Stands in for a provider in tests and in the offline evaluation. It never uses the network.

    `reply` gets (system, messages, schema) and returns the reply, or raises.
    """

    def __init__(self, reply: Callable[[str, list[dict], type[BaseModel]], BaseModel]):
        self.reply = reply
        self.calls: list[tuple[str, list[dict], type[BaseModel], bool]] = []

    def ask(self, system, messages, schema, smart=False):
        self.calls.append((system, list(messages), schema, smart))
        return self.reply(system, messages, schema)


def from_env() -> LLM:
    """The provider named in LLM_PROVIDER, keys from the app's secrets, .env or the environment."""
    provider = settings.get("LLM_PROVIDER", "anthropic").lower()
    models = {
        size: settings.get(f"LLM_MODEL_{size.upper()}")
        or (DEFAULT_MODELS[size] if provider == "anthropic" else "")
        for size in DEFAULT_MODELS
    }
    if provider not in ("anthropic", "openai"):
        raise NoKey("LLM_PROVIDER must be anthropic or openai.")
    key = f"{provider.upper()}_API_KEY"
    if not settings.get(key):
        raise NoKey(f"The AI analyst needs {key} in .env, or in the app's secrets when deployed.")
    for size, model in models.items():
        if not model or "<" in model or " " in model:  # empty, or still the example text
            name = f"LLM_MODEL_{size.upper()}"
            raise NoKey(f"{name} in .env or the app's secrets needs the name of a model.")
    return AnthropicLLM(models) if provider == "anthropic" else OpenAILLM(models)


def _kind(name: str) -> tuple[type, ...]:
    """The error class `name` of each SDK that is loaded. One that is not loaded raised nothing."""
    return tuple(getattr(sys.modules[sdk], name) for sdk in ("anthropic", "openai")
                 if sdk in sys.modules)  # fmt: skip


def _explain(error: Exception) -> LLMError:
    """Plain words for a provider error. The original text stays out: it may hold request data."""
    if isinstance(error, _kind("AuthenticationError")):
        return LLMError("The AI provider did not accept the API key. Check it in the .env file.")
    if isinstance(error, _kind("RateLimitError")):
        return LLMError("The AI provider is busy or the usage limit is reached. Try again later.")
    if isinstance(error, _kind("APITimeoutError")):  # a kind of connection error, so it is first
        return LLMError("The AI provider took too long to answer. Try again in a moment.")
    if isinstance(error, _kind("APIConnectionError")):
        return LLMError("The AI provider could not be reached. Check the internet connection.")
    if isinstance(error, ValidationError):
        return LLMError("The AI model's answer was cut off or malformed. Try again.")
    status = getattr(error, "status_code", None)
    return LLMError(f"The AI provider returned an error{f' ({status})' if status else ''}.")
