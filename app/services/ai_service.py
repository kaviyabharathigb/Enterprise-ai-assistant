from collections.abc import Sequence

from app.integrations.gemini.client import GeminiClient


class AIService:
    def __init__(self, gemini_client: GeminiClient | None = None) -> None:
        self._gemini_client = gemini_client or GeminiClient()

    def generate_response(
        self,
        message: str,
        history: Sequence[tuple[str, str]] = (),
        references: Sequence[tuple[str, str]] = (),
    ) -> str:
        response_text = self._gemini_client.generate_text(message, history, references)
        if not response_text or not response_text.strip():
            raise RuntimeError("AI returned an empty response")
        return response_text.strip()


ai_service = AIService()
