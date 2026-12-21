"""The only place that talks to an LLM. The provider and models come from environment variables.

Every call asks for one structured reply: a Pydantic model that the provider fills in.
"""

import os
from collections.abc import Callable
from typing import NamedTuple, Protocol

import anthropic
import openai
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

MAX_TOKENS = 16_000  # thinking counts too, so a low limit would cut answers off
TIMEOUT = 90  # seconds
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


class LLM(Protocol):
    def ask(
        self, system: str, messages: list[dict], schema: type[BaseModel], smart: bool = False
    ) -> BaseModel: ...


class AnthropicLLM:
    def __init__(self, models: dict[str, str], client: anthropic.Anthropic | None = None):
        self.models = models
        self.client = client or anthropic.Anthropic(timeout=TIMEOUT)
        self.usage: list[Tokens] = []

    def ask(self, system, messages, schema, smart=False):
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
        if reply.stop_reason == "refusal":
            raise LLMError("The AI model declined this request. Try asking it another way.")
        if reply.parsed_output is None:
            raise LLMError("The AI model gave no usable answer. Try again.")
        return reply.parsed_output


class OpenAILLM:
    def __init__(self, models: dict[str, str], client: openai.OpenAI | None = None):
        self.models = models
        self.client = client or openai.OpenAI(timeout=TIMEOUT)
        self.usage: list[Tokens] = []

    def ask(self, system, messages, schema, smart=False):
        try:
            reply = self.client.responses.parse(
                model=self.models["smart" if smart else "fast"],
                max_output_tokens=MAX_TOKENS,
                instructions=system,
                input=messages,
                text_format=schema,
            )
        except (openai.OpenAIError, ValidationError) as error:
            raise _explain(error) from error
        if used := getattr(reply, "usage", None):
            cached = used.input_tokens_details.cached_tokens
            new = used.input_tokens - cached
            self.usage.append(Tokens(reply.model, new, cached, used.output_tokens))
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
    """The provider named in LLM_PROVIDER, with keys from .env or the environment."""
    load_dotenv()
    provider = os.environ.get("LLM_PROVIDER", "anthropic").strip().lower()
    models = {
        size: os.environ.get(f"LLM_MODEL_{size.upper()}", "").strip()
        or (DEFAULT_MODELS[size] if provider == "anthropic" else "")
        for size in DEFAULT_MODELS
    }
    if provider not in ("anthropic", "openai"):
        raise NoKey("LLM_PROVIDER must be anthropic or openai.")
    key = f"{provider.upper()}_API_KEY"
    if not os.environ.get(key, "").strip():
        raise NoKey(f"The AI analyst needs {key} in the .env file.")
    for size, model in models.items():
        if not model or "<" in model or " " in model:  # empty, or still the example text
            raise NoKey(f"LLM_MODEL_{size.upper()} in the .env file needs the name of a model.")
    return AnthropicLLM(models) if provider == "anthropic" else OpenAILLM(models)


def _explain(error: Exception) -> LLMError:
    """Plain words for a provider error. The original text stays out: it may hold request data."""
    if isinstance(error, (anthropic.AuthenticationError, openai.AuthenticationError)):
        return LLMError("The AI provider did not accept the API key. Check it in the .env file.")
    if isinstance(error, (anthropic.RateLimitError, openai.RateLimitError)):
        return LLMError("The AI provider is busy or the usage limit is reached. Try again later.")
    if isinstance(error, (anthropic.APIConnectionError, openai.APIConnectionError)):
        return LLMError("The AI provider could not be reached. Check the internet connection.")
    if isinstance(error, ValidationError):
        return LLMError("The AI model's answer was cut off or malformed. Try again.")
    status = getattr(error, "status_code", None)
    return LLMError(f"The AI provider returned an error{f' ({status})' if status else ''}.")
