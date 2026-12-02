from unittest import TestCase
from unittest.mock import Mock, patch

import requests

from tools.shorturl_client import ShortURLClient, ShortURLRequestError, web_url


def response(status=200, data=None):
    return Mock(status_code=status, json=Mock(return_value=data))


class TestShortURLClient(TestCase):
    def setUp(self):
        self.client = ShortURLClient("Bearer fixture-token")
        self.destination = "https://example.org/%E5%86%AC?step=2&campaign=a%20b#top"

    @patch("tools.shorturl_client.requests.request")
    def test_create_preserves_destination_and_returns_link(self, request):
        request.return_value = response(
            data={"success": True, "data": {"url": "https://surl.id/fixture"}}
        )
        self.assertEqual(
            self.client.shorten(self.destination), "https://surl.id/fixture"
        )
        request.assert_called_once_with(
            "POST",
            "https://api.acedata.cloud/shorturl",
            headers={
                "Authorization": "Bearer fixture-token",
                "Accept": "application/json",
            },
            timeout=(4, 20),
            allow_redirects=False,
            json={"content": self.destination},
        )

    @patch("tools.shorturl_client.requests.request")
    def test_credentials_read_only(self, request):
        request.return_value = response(data={"data": [{"id": "fixture"}]})
        self.client.validate()
        request.assert_called_once_with(
            "GET",
            "https://api.acedata.cloud/v1/models",
            headers=self.client.headers,
            timeout=(4, 20),
            allow_redirects=False,
        )

    @patch("tools.shorturl_client.requests.request")
    def test_invalid_input_never_calls_api(self, request):
        for value in (
            None,
            "//example.org/a",
            "mailto:test@example.org",
            "https://user:pass@example.org",
            "https://example.org:76543",
            "https://example.org/a b",
            "https://example.org/a\nb",
        ):
            with self.subTest(value=value), self.assertRaises((TypeError, ValueError)):
                self.client.shorten(value)
        request.assert_not_called()

    @patch("tools.shorturl_client.requests.request")
    def test_http_errors_do_not_retry_or_echo_secret(self, request):
        for status in (301, 401, 403, 429, 500):
            request.reset_mock()
            request.return_value = response(status, {"error": "fixture-token"})
            with (
                self.subTest(status=status),
                self.assertRaises(ShortURLRequestError) as caught,
            ):
                self.client.shorten(self.destination)
            self.assertNotIn("fixture-token", str(caught.exception))
            request.assert_called_once()
            request.return_value.json.assert_not_called()

    @patch("tools.shorturl_client.requests.request")
    def test_rejects_bad_response(self, request):
        for data in (
            [],
            {"success": False},
            {"success": True, "data": {"url": "javascript:alert(1)"}},
        ):
            request.return_value = response(data=data)
            with self.subTest(data=data), self.assertRaises(ShortURLRequestError):
                self.client.shorten(self.destination)
        request.return_value.json.side_effect = ValueError("private result")
        with self.assertRaisesRegex(ShortURLRequestError, "invalid JSON"):
            self.client.shorten(self.destination)

    @patch(
        "tools.shorturl_client.requests.request", side_effect=requests.Timeout("secret")
    )
    def test_timeout_has_no_retry(self, request):
        with self.assertRaisesRegex(ShortURLRequestError, "Could not reach"):
            self.client.shorten(self.destination)
        request.assert_called_once()

    def test_credential_and_url_format(self):
        self.assertEqual(web_url(" http://example.org "), "http://example.org")
        for token in (None, " ", "Bearer", "x\ny", "á"):
            with self.subTest(token=token), self.assertRaises((TypeError, ValueError)):
                ShortURLClient(token)
