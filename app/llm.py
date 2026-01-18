from __future__ import annotations

from anthropic import Anthropic

from app.config import Settings


class ClaudeClient:
    def __init__(self, settings: Settings) -> None:
        if not settings.anthropic_api_key:
            raise ValueError("Falta ANTHROPIC_API_KEY en el entorno.")
        self.client = Anthropic(api_key=settings.anthropic_api_key)
        self.model = settings.claude_model

    def ask(self, prompt: str) -> str:
        message = self.client.messages.create(
            model=self.model,
            max_tokens=800,
            temperature=0.2,
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text

