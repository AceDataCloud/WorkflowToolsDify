import base64
import json
import unittest
from unittest.mock import patch

import requests

from tools.gemini_document_client import API, MODEL, GeminiDocument

PDF = base64.b64encode(b"%PDF-1.4\ndocument fixture").decode()
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\nimage fixture").decode()
FIELDS = '{"order_id":"string","quantity":"integer","received":"boolean"}'
EXPECTED = {"order_id": "A-42", "quantity": 7, "received": None}


class Reply:
    def __init__(self, value=None, status=200):
        self.body = json.dumps(value).encode()
        self.status_code = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def iter_content(self, chunk_size):
        yield self.body


def completed(fields, finish="STOP"):
    return {
        "candidates": [
            {
                "finishReason": finish,
                "content": {
                    "parts": [
                        {"thought": True, "text": "Hidden model content."},
                        {"text": json.dumps(fields)},
                    ]
                },
            }
        ]
    }


class DocumentExtractionTests(unittest.TestCase):
    def setUp(self):
        self.client = GeminiDocument("unit-test-key")

    @patch("tools.gemini_document_client.requests.request")
    def test_native_pdf_schema_and_typed_output(self, request):
        request.return_value = Reply(completed(EXPECTED))
        self.assertEqual(self.client.extract(PDF, "application/pdf", FIELDS), EXPECTED)
        request.assert_called_once()
        self.assertEqual(
            request.call_args.args, ("POST", f"{API}/v1/models/{MODEL}:generateContent")
        )
        body = request.call_args.kwargs["json"]
        self.assertEqual(
            body["contents"][0]["parts"],
            [{"inlineData": {"mimeType": "application/pdf", "data": PDF}}],
        )
        self.assertNotIn("tools", body)
        self.assertEqual(
            body["generationConfig"]["responseMimeType"], "application/json"
        )
        self.assertEqual(
            body["generationConfig"]["responseSchema"],
            {
                "type": "OBJECT",
                "properties": {
                    "order_id": {"type": "STRING", "nullable": True},
                    "quantity": {"type": "INTEGER", "nullable": True},
                    "received": {"type": "BOOLEAN", "nullable": True},
                },
                "required": ["order_id", "quantity", "received"],
            },
        )
        self.assertFalse(request.call_args.kwargs["allow_redirects"])

    @patch("tools.gemini_document_client.requests.request")
    def test_native_inline_png(self, request):
        request.return_value = Reply(completed(EXPECTED))
        self.assertEqual(self.client.extract(PNG, "image/png", FIELDS), EXPECTED)
        self.assertEqual(
            request.call_args.kwargs["json"]["contents"][0]["parts"][0]["inlineData"][
                "mimeType"
            ],
            "image/png",
        )

    @patch("tools.gemini_document_client.requests.request")
    def test_validation_is_only_model_catalog(self, request):
        request.return_value = Reply({"data": [{"id": MODEL}]})
        self.assertIsNone(self.client.validate())
        self.assertEqual(request.call_args.args, ("GET", f"{API}/v1/models"))
        self.assertIsNone(request.call_args.kwargs["json"])
        request.return_value = Reply({"data": []})
        with self.assertRaisesRegex(RuntimeError, "does not expose"):
            self.client.validate()

    @patch("tools.gemini_document_client.requests.request")
    def test_invalid_inputs_stop_before_transport(self, request):
        for content, mime, fields in [
            ("https://example.test/test.pdf", "application/pdf", FIELDS),
            (PNG, "application/pdf", FIELDS),
            (PDF, "text/html", FIELDS),
            (PDF, "application/pdf", '{"quantity":"array"}'),
            (PDF, "application/pdf", '{"#invalid":"string"}'),
        ]:
            with (
                self.subTest(mime=mime, fields=fields),
                self.assertRaises(RuntimeError),
            ):
                self.client.extract(content, mime, fields)
        with (
            patch("tools.gemini_document_client.MAX_DOCUMENT", 8),
            self.assertRaises(RuntimeError),
        ):
            self.client.extract(PDF, "application/pdf", FIELDS)
        request.assert_not_called()

    @patch("tools.gemini_document_client.requests.request")
    def test_provider_schema_mismatch_is_rejected(self, request):
        for data in [
            {"order_id": "A-42", "quantity": True, "received": None},
            {"order_id": "A-42", "quantity": 7},
            {"order_id": "A-42", "quantity": 7, "received": None, "extra": True},
        ]:
            request.return_value = Reply(completed(data))
            with self.assertRaisesRegex(RuntimeError, "wrong type|requested schema"):
                self.client.extract(PDF, "application/pdf", FIELDS)

    @patch("tools.gemini_document_client.requests.request")
    def test_provider_safety_and_shape_errors(self, request):
        for data in (completed(EXPECTED, finish="SAFETY"), {"candidates": []}, []):
            request.return_value = Reply(data)
            with self.assertRaisesRegex(RuntimeError, "complete|invalid response"):
                self.client.extract(PDF, "application/pdf", FIELDS)

    @patch("tools.gemini_document_client.requests.request")
    def test_typical_errors_are_sanitized_without_retry(self, request):
        for code, summary in [
            (302, "did not return"),
            (403, "permission"),
            (429, "rate limit"),
        ]:
            request.reset_mock()
            request.return_value = Reply({"body": "unit-test-key sensitive text"}, code)
            with self.assertRaisesRegex(RuntimeError, summary) as error:
                self.client.extract(PDF, "application/pdf", FIELDS)
            self.assertNotIn("unit-test-key", str(error.exception))
            request.assert_called_once()
        request.side_effect = requests.Timeout("unit-test-key")
        with self.assertRaisesRegex(RuntimeError, "connection") as error:
            self.client.extract(PDF, "application/pdf", FIELDS)
        self.assertNotIn("unit-test-key", str(error.exception))
