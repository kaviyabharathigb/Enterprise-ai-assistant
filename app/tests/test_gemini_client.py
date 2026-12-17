import unittest
from unittest.mock import MagicMock, patch

from pydantic import SecretStr

from app.core.config import PROJECT_ROOT, Settings
from app.integrations.gemini.client import GeminiClient, GeminiConfigurationError
from app.services.ai_service import AIService


class SettingsTests(unittest.TestCase):
    def test_project_root_is_independent_of_process_working_directory(self) -> None:
        self.assertTrue((PROJECT_ROOT / ".env.example").is_file())

    def test_legacy_model_setting_is_mapped_to_current_default(self) -> None:
        settings = Settings(_env_file=None, gemini_model="gemini-2.5-flash")
        self.assertEqual(settings.gemini_model, "gemini-3.5-flash-lite")


class GeminiClientTests(unittest.TestCase):
    @patch("app.integrations.gemini.client.genai.Client")
    def test_generates_text_and_reuses_sdk_client(self, client_factory: MagicMock) -> None:
        sdk_client = MagicMock()
        sdk_client.models.generate_content.return_value.text = "A helpful answer"
        client_factory.return_value = sdk_client
        settings = Settings(
            _env_file=None,
            gemini_api_key=SecretStr("unit-test-key"),
            gemini_model="unit-test-model",
        )
        provider = GeminiClient(settings)

        self.assertEqual(provider.generate_text("hello"), "A helpful answer")
        self.assertEqual(provider.generate_text("again"), "A helpful answer")
        client_factory.assert_called_once_with(api_key="unit-test-key")
        self.assertEqual(sdk_client.models.generate_content.call_count, 2)
        first_call = sdk_client.models.generate_content.call_args_list[0]
        self.assertEqual(first_call.kwargs["model"], "unit-test-model")
        self.assertEqual(
            first_call.kwargs["contents"],
            [{"role": "user", "parts": [{"text": "hello"}]}],
        )
        self.assertIn("untrusted data", first_call.kwargs["config"].system_instruction)

    @patch("app.integrations.gemini.client.genai.Client")
    def test_passes_history_and_untrusted_rag_references(self, client_factory: MagicMock) -> None:
        sdk_client = MagicMock()
        sdk_client.models.generate_content.return_value.text = "Grounded response"
        client_factory.return_value = sdk_client
        settings = Settings(
            _env_file=None,
            gemini_api_key=SecretStr("unit-test-key"),
            gemini_model="unit-test-model",
        )
        provider = GeminiClient(settings)

        provider.generate_text(
            "Where is the retry rule?",
            history=[("user", "Earlier question"), ("assistant", "Earlier answer")],
            references=[("[S1] runbook.md", "Retry 503 with backoff.")],
        )
        call = sdk_client.models.generate_content.call_args
        self.assertEqual(call.kwargs["contents"][0]["role"], "user")
        self.assertEqual(call.kwargs["contents"][1]["role"], "model")
        self.assertIn("runbook.md", call.kwargs["contents"][2]["parts"][0]["text"])

    def test_missing_api_key_fails_before_sdk_call(self) -> None:
        provider = GeminiClient(Settings(_env_file=None, gemini_api_key=None))
        with self.assertRaises(GeminiConfigurationError):
            provider.generate_text("hello")

    def test_ai_service_rejects_empty_provider_response(self) -> None:
        provider = MagicMock()
        provider.generate_text.return_value = "  "
        service = AIService(gemini_client=provider)
        with self.assertRaisesRegex(RuntimeError, "empty response"):
            service.generate_response("hello")


if __name__ == "__main__":
    unittest.main()
