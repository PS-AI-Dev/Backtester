"""The AI completion boundary (DIP): routers and generators depend on this
interface; tests substitute a fake, so the suite never touches the network.

The real implementation calls the Anthropic API and needs ``ANTHROPIC_API_KEY``
(or an ``ant auth login`` profile) in the environment.
"""

from abc import ABC, abstractmethod
from typing import Optional


class AIClient(ABC):
    """One-shot text completion, optionally constrained to a JSON schema."""

    @abstractmethod
    def complete(self, system: str, prompt: str, json_schema: Optional[dict] = None) -> str:
        """Returns the response text; valid JSON when ``json_schema`` is given."""


class AnthropicAIClient(AIClient):
    MODEL = "claude-opus-4-8"

    def __init__(self) -> None:
        import anthropic  # deferred so the UI works without the extra installed

        self._client = anthropic.Anthropic()

    def complete(self, system: str, prompt: str, json_schema: Optional[dict] = None) -> str:
        kwargs = {}
        if json_schema is not None:
            kwargs["output_config"] = {"format": {"type": "json_schema", "schema": json_schema}}
        with self._client.messages.stream(
            model=self.MODEL,
            max_tokens=32000,
            thinking={"type": "adaptive"},
            system=system,
            messages=[{"role": "user", "content": prompt}],
            **kwargs,
        ) as stream:
            message = stream.get_final_message()
        return next(block.text for block in message.content if block.type == "text")
