import json
from unittest import TestCase
from unittest.mock import Mock, patch

import requests
import yaml

from tools.localization_client import LOCALES, LocalizationClient, LocalizationError
from tools.localization_content import LocalizationContent


class TestLocalization(TestCase):
    def setUp(self):
        self.client = LocalizationClient("fixture-key")
        self.source = {
            "heading": "Hello, {{ name }}. Count: %d / %s",
            "item/~category": [
                {"text": "Welcome, ${name}!"},
                42,
                False,
                None,
                "",
                "  ",
            ],
            "empty": {},
        }
        self.translated = {
            "/heading": "你好，{{ name }}。数量：%d / %s",
            "/item~1~0category/0/text": "欢迎，${name}！",
        }

    @patch("tools.localization_client.requests.request")
    def test_json_uses_flat_string_leaves_and_restores_structure(self, request):
        request.return_value = Mock(status_code=200)
        request.return_value.json.return_value = {
            "locale": "zh-CN",
            "data": self.translated,
        }
        actual = self.client.translate(json.dumps(self.source), "json", "zh-CN")
        reopened = json.loads(actual)
        self.assertEqual(reopened["heading"], self.translated["/heading"])
        self.assertEqual(
            reopened["item/~category"],
            [
                {"text": self.translated["/item~1~0category/0/text"]},
                42,
                False,
                None,
                "",
                "  ",
            ],
        )
        self.assertEqual(reopened["empty"], {})
        request.assert_called_once_with(
            "POST",
            "https://api.acedata.cloud/localization/translate",
            headers=self.client.headers,
            timeout=(4, 45),
            allow_redirects=False,
            json={
                "input": {
                    "/heading": self.source["heading"],
                    "/item~1~0category/0/text": "Welcome, ${name}!",
                },
                "locale": "zh-CN",
                "extension": "json",
                "model": "gpt-3.5",
            },
        )

    @patch("tools.localization_client.requests.request")
    def test_string_preserves_supported_placeholders(self, request):
        request.return_value = Mock(status_code=200)
        request.return_value.json.return_value = {
            "locale": "zh-CN",
            "data": {"/text": "操作 %1$d：{name} / %% / %(item)s。"},
        }
        actual = self.client.translate(
            "{name} / %(item)s: action %1$d / %%", "text", "zh-CN"
        )
        self.assertEqual(actual, "操作 %1$d：{name} / %% / %(item)s。")
        self.assertEqual(
            request.call_args.kwargs["json"]["input"],
            {"/text": "{name} / %(item)s: action %1$d / %%"},
        )

    def test_root_array_and_existing_numeric_values(self):
        content = LocalizationContent('[{"title":"A"},[false,null,12.5,"B"]]', "json")
        self.assertEqual(content.messages, {"/0/title": "A", "/1/3": "B"})
        self.assertEqual(
            json.loads(content.restore({"/0/title": "一", "/1/3": "二"})),
            [{"title": "一"}, [False, None, 12.5, "二"]],
        )

    def test_paths_and_placeholder_order_are_guarded(self):
        for changed in (
            {},
            {**self.translated, "/new": "extra"},
            {**self.translated, "/heading": "你好 %d / %s"},
            {**self.translated, "/heading": "你好 {{ name }} %s / %d"},
            {**self.translated, "/heading": 0},
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                LocalizationContent(json.dumps(self.source), "json").restore(changed)

    @patch("tools.localization_client.requests.request")
    def test_invalid_input_never_calls_api(self, request):
        for name, value, locale in (
            ("json", "{}", "en"),
            ("json", '[42, null, false, ""]', "en"),
            ("json", '{"a":"x","a":"y"}', "en"),
            ("json", '{"a":"x","b":1e309}', "en"),
            ("json", '{"a":"x","b":NaN}', "en"),
            ("json", '"literal"', "en"),
            ("text", " ", "en"),
            ("text", "冬" * 400, "en"),
            ("text", "A" * 5000, "en"),
            ("text", None, "en"),
            ("html", "body", "en"),
            ("text", "word", "unknown"),
        ):
            with (
                self.subTest(name=name, value_type=type(value), locale=locale),
                self.assertRaises((ValueError, TypeError)),
            ):
                self.client.translate(value, name, locale)
        request.assert_not_called()

    @patch("tools.localization_client.requests.request")
    def test_invalid_locale_in_response_fails(self, request):
        request.return_value = Mock(status_code=200)
        request.return_value.json.return_value = {
            "locale": "es",
            "data": {"/text": "Hola"},
        }
        with self.assertRaisesRegex(LocalizationError, "requested locale"):
            self.client.translate("Hello", "text", "zh-CN")
        request.assert_called_once()

    @patch("tools.localization_client.requests.request")
    def test_http_and_timeout_do_not_retry_or_echo_credentials(self, request):
        for status in (301, 400, 401, 403, 429, 500):
            request.reset_mock()
            request.return_value = Mock(status_code=status)
            request.return_value.json.return_value = {"error": "fixture-key"}
            with (
                self.subTest(status=status),
                self.assertRaises(LocalizationError) as caught,
            ):
                self.client.translate("Hello", "text", "zh-CN")
            self.assertNotIn("fixture-key", str(caught.exception))
            request.assert_called_once()
            request.return_value.json.assert_not_called()
        request.reset_mock()
        request.side_effect = requests.Timeout("fixture-key")
        with self.assertRaisesRegex(LocalizationError, "original request history"):
            self.client.translate("Hello", "text", "zh-CN")
        request.assert_called_once()

    @patch("tools.localization_client.requests.request")
    def test_read_only_validation(self, request):
        request.return_value = Mock(status_code=200)
        request.return_value.json.return_value = {"data": [{"id": "fixture"}]}
        self.client.validate()
        request.assert_called_once_with(
            "GET",
            "https://api.acedata.cloud/v1/models",
            headers=self.client.headers,
            timeout=(4, 45),
            allow_redirects=False,
        )

    def test_tool_options_match_runtime(self):
        with open("tools/localize.yaml") as config:
            spec = yaml.safe_load(config)
        locale = next(
            parameter
            for parameter in spec["parameters"]
            if parameter["name"] == "locale"
        )
        self.assertEqual(
            tuple(option["value"] for option in locale["options"]), LOCALES
        )
