"""Focused tests for Ollama client success and error paths."""

import io
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

from modules import ollama_client


class OllamaClientTests(unittest.TestCase):
    @patch.object(ollama_client, "list_available_models")
    def test_verify_connection_uses_model_list_endpoint(self, list_models):
        list_models.return_value = [ollama_client.OLLAMA_MODEL]

        self.assertTrue(ollama_client.verify_connection())
        list_models.assert_called_once_with()

    @patch.object(ollama_client, "list_available_models")
    def test_model_matching_is_exact(self, list_models):
        list_models.return_value = ["llama3.2:3b-instruct"]

        self.assertFalse(ollama_client.is_model_available("llama3.2:3b"))

    @patch.object(ollama_client, "_request_json")
    def test_generate_response_posts_non_streaming_chat(self, request_json):
        request_json.return_value = {
            "message": {
                "role": "assistant",
                "content": "  Hello, blue is a color.  ",
            }
        }

        response = ollama_client.generate_response(
            "Say hello.", system_prompt="Be concise."
        )

        self.assertEqual(response, "Hello, blue is a color.")
        self.assertEqual(request_json.call_count, 1)
        path, payload = request_json.call_args.args
        self.assertEqual(path, "/api/chat")
        self.assertEqual(payload["model"], ollama_client.OLLAMA_MODEL)
        self.assertFalse(payload["stream"])
        self.assertNotIn("options", payload)
        self.assertEqual(payload["messages"][0]["role"], "system")

    @patch.object(ollama_client, "_request_json")
    def test_temperature_is_sent_in_ollama_options(self, request_json):
        request_json.return_value = {
            "message": {"role": "assistant", "content": "Hello."}
        }

        ollama_client.generate_response("Say hello.", temperature=0.35)

        payload = request_json.call_args.args[1]
        self.assertEqual(payload["options"], {"temperature": 0.35})

    def test_invalid_temperature_is_rejected(self):
        for temperature in (True, -0.1, 1.1, float("nan")):
            with self.subTest(temperature=temperature):
                with self.assertRaises((TypeError, ValueError)):
                    ollama_client.generate_response("Hello.", temperature=temperature)

    @patch.object(ollama_client, "_request_json")
    def test_empty_prompt_is_rejected_before_request(self, request_json):
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            ollama_client.generate_response("  ")
        request_json.assert_not_called()

    @patch.object(
        ollama_client,
        "_request_json",
        side_effect=ollama_client.OllamaHTTPError(404, "model not found"),
    )
    def test_missing_model_has_manual_resolution(self, request_json):
        with self.assertRaises(ollama_client.OllamaModelNotFoundError) as raised:
            ollama_client.generate_response("Hello.")

        self.assertIn("ollama pull llama3.2:3b", str(raised.exception))
        request_json.assert_called_once()
        self.assertEqual(request_json.call_args.args[0], "/api/chat")

    def test_timeout_is_reported_as_connection_error(self):
        with patch.object(ollama_client, "urlopen", side_effect=TimeoutError):
            with self.assertRaises(ollama_client.OllamaConnectionError):
                ollama_client._request_json("/api/tags")

    def test_connection_refused_is_reported_with_diagnostic(self):
        error = URLError(ConnectionRefusedError("connection refused"))
        with patch.object(ollama_client, "urlopen", side_effect=error):
            with self.assertRaisesRegex(
                ollama_client.OllamaConnectionError, "Could not connect to Ollama"
            ):
                ollama_client._request_json("/api/tags")

    def test_invalid_json_is_reported(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b"{not-json"
        with patch.object(ollama_client, "urlopen", return_value=response):
            with self.assertRaises(ollama_client.OllamaResponseError):
                ollama_client._request_json("/api/tags")

    def test_unexpected_json_top_level_shape_is_reported(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b"[]"
        with patch.object(ollama_client, "urlopen", return_value=response):
            with self.assertRaisesRegex(
                ollama_client.OllamaResponseError, "expected a JSON object"
            ):
                ollama_client._request_json("/api/tags")

    def test_http_error_preserves_status_and_body(self):
        error = HTTPError(
            "http://localhost:11434/api/tags",
            500,
            "server error",
            hdrs=None,
            fp=io.BytesIO(b"service unavailable"),
        )
        with patch.object(ollama_client, "urlopen", side_effect=error):
            with self.assertRaises(ollama_client.OllamaHTTPError) as raised:
                ollama_client._request_json("/api/tags")

        self.assertEqual(raised.exception.status_code, 500)
        self.assertIn("service unavailable", str(raised.exception))

    @patch.object(ollama_client, "_request_json")
    def test_model_not_found_http_response_is_specific(self, request_json):
        request_json.side_effect = ollama_client.OllamaHTTPError(
            404,
            "model not found",
        )

        with self.assertRaises(ollama_client.OllamaModelNotFoundError):
            ollama_client.generate_response("Hello.")

    @patch.object(ollama_client, "_request_json")
    def test_empty_assistant_response_is_rejected(self, request_json):
        request_json.return_value = {
            "message": {"role": "assistant", "content": "  "}
        }

        with self.assertRaisesRegex(
            ollama_client.OllamaResponseError, "empty assistant response"
        ):
            ollama_client.generate_response("Hello.")

    @patch.object(ollama_client, "_request_json")
    def test_missing_assistant_message_is_rejected(self, request_json):
        request_json.return_value = {"unexpected": "structure"}

        with self.assertRaisesRegex(
            ollama_client.OllamaResponseError, "message object"
        ):
            ollama_client.generate_response("Hello.")


if __name__ == "__main__":
    unittest.main()
