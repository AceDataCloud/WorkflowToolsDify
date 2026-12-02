from unittest import TestCase
from unittest.mock import Mock, patch

import requests

from tools.webextrator_client import WebExtratorClient, WebExtratorError
from tools.webextrator_contracts import FIELDS_LIMIT, public_url, task_result

SOURCE = "https://example.org/article?view=full"
FINAL = "https://example.org/article/"
TASK = "fixture-original-task-a"
TRACE = "fixture-original-trace-a"
EXTRACT = {
    "kind": "extract",
    "url": SOURCE,
    "finalUrl": FINAL,
    "title": "Public article",
    "markdown": "# Article",
    "contentType": "article",
    "structured": {
        "schemaOrg": {"primary": {"type": "Article", "headline": "Article"}}
    },
}
RENDER = {
    "kind": "render",
    "url": SOURCE,
    "finalUrl": FINAL,
    "title": "Public view",
    "status": 200,
    "text": "Example text",
    "html": "<!doctype html><p>Example text</p>",
}


def http(status, payload):
    return Mock(status_code=status, json=Mock(return_value=payload))


def terminal(data):
    return {"success": True, "task_id": TASK, "trace_id": TRACE, "data": data}


def task(kind, response=None):
    return {"id": TASK, "trace_id": TRACE, "type": kind, "response": response}


class TestWebExtrator(TestCase):
    def setUp(self):
        self.client = WebExtratorClient("fixture-key")

    @patch("tools.webextrator_client.requests.request")
    def test_extract_is_one_fixed_request_with_structured_markdown(self, request):
        request.return_value = http(200, terminal(EXTRACT))
        result = self.client.extract(SOURCE, "article")
        self.assertEqual(
            (
                result["status"],
                result["task_id"],
                result["trace_id"],
                result["final_url"],
            ),
            ("completed", TASK, TRACE, FINAL),
        )
        self.assertEqual(result["structured"], EXTRACT["structured"])
        self.assertEqual(result["markdown"], "# Article")
        request.assert_called_once_with(
            "POST",
            "https://api.acedata.cloud/webextrator/extract",
            headers=self.client.headers,
            timeout=(4, 25),
            allow_redirects=False,
            json={
                "url": SOURCE,
                "async": False,
                "wait_until": "domcontentloaded",
                "timeout": 15,
                "expected_type": "article",
                "enable_llm": False,
            },
        )

    @patch("tools.webextrator_client.requests.request")
    def test_render_preserves_http_status_and_inert_outputs(self, request):
        request.return_value = http(200, terminal(RENDER))
        done = self.client.render(SOURCE)
        self.assertEqual(
            (
                done["status"],
                done["rendered_text"],
                done["rendered_html"],
                done["page_http_status"],
            ),
            ("completed", RENDER["text"], RENDER["html"], 200),
        )
        request.assert_called_once_with(
            "POST",
            "https://api.acedata.cloud/webextrator/render",
            headers=self.client.headers,
            timeout=(4, 25),
            allow_redirects=False,
            json={
                "url": SOURCE,
                "async": False,
                "wait_until": "domcontentloaded",
                "timeout": 15,
            },
        )

    @patch("tools.webextrator_client.requests.request")
    def test_rejects_non_public_forms_before_request(self, request):
        for value in (
            None,
            "file:///tmp/fixture",
            "http://localhost/",
            "https://example.local/",
            "https://192.0.2.1/",
            "https://user@example.org/",
            "https://example.org/a b",
        ):
            with self.subTest(value=value), self.assertRaises((ValueError, TypeError)):
                self.client.render(value)
        self.assertEqual(
            public_url(" https://münchen.example.org/a?q=1 "),
            "https://münchen.example.org/a?q=1",
        )
        request.assert_not_called()

    @patch("tools.webextrator_client.requests.request")
    def test_task_supports_direct_result_and_wrapped_terminal(self, request):
        request.side_effect = [
            http(200, task("render", RENDER)),
            http(
                200,
                {"task": task("extract", {"success": True, "data": terminal(EXTRACT)})},
            ),
        ]
        a = self.client.get_task("id", TASK, "0")
        b = self.client.get_task("trace_id", TRACE, "0")
        self.assertEqual(
            (a["status"], a["kind"], a["rendered_text"]),
            ("completed", "render", RENDER["text"]),
        )
        self.assertEqual(
            (b["status"], b["kind"], b["markdown"]),
            ("completed", "extract", EXTRACT["markdown"]),
        )
        self.assertEqual(
            [x.kwargs["json"] for x in request.call_args_list],
            [
                {"action": "retrieve", "id": TASK},
                {"action": "retrieve", "trace_id": TRACE},
            ],
        )

    @patch("tools.webextrator_client.sleep")
    @patch("tools.webextrator_client.requests.request")
    def test_wait_queries_only_the_same_origin(self, request, sleep):
        request.side_effect = [
            http(200, task("extract")),
            http(200, task("extract", EXTRACT)),
        ]
        response = self.client.get_task("trace_id", TRACE, "10")
        self.assertEqual(response["status"], "completed")
        self.assertEqual(
            [x.args[1] for x in request.call_args_list],
            ["https://api.acedata.cloud/webextrator/tasks"] * 2,
        )
        self.assertEqual(
            [x.kwargs["json"] for x in request.call_args_list],
            [{"action": "retrieve", "trace_id": TRACE}] * 2,
        )
        sleep.assert_called_once_with(2)

    def test_task_states_and_identity(self):
        self.assertEqual(task_result({}, "id", TASK)["status"], "unresolved")
        self.assertEqual(
            task_result({"task": None}, "id", TASK)["status"], "unresolved"
        )
        self.assertEqual(task_result(task("extract"), "id", TASK)["status"], "pending")
        failure = task_result(
            task(
                "extract",
                {
                    "success": False,
                    "error": {"code": "antibot_blocked", "message": "private fixture"},
                },
            ),
            "id",
            TASK,
        )
        self.assertEqual(
            (failure["status"], failure["error_code"]), ("failed", "antibot_blocked")
        )
        self.assertNotIn("private", str(failure))
        with self.assertRaisesRegex(ValueError, "requested original task"):
            task_result(task("extract", EXTRACT), "id", "some-other-id")
        with self.assertRaisesRegex(ValueError, "terminal response"):
            task_result(
                task("extract", {**terminal(EXTRACT), "task_id": "some-other-id"}),
                "id",
                TASK,
            )

    def test_page_failure_and_output_caps(self):
        error = task_result(task("render", {**RENDER, "status": 403}), "id", TASK)
        self.assertEqual(
            (error["status"], error["page_http_status"], error["rendered_html"]),
            ("failed", 403, ""),
        )
        bounded = task_result(
            task(
                "extract",
                {
                    **EXTRACT,
                    "markdown": "x" * (FIELDS_LIMIT + 1),
                    "structured": {"value": "x" * (FIELDS_LIMIT + 1)},
                },
            ),
            "id",
            TASK,
        )
        self.assertEqual(
            (bounded["truncated"], len(bounded["markdown"]), bounded["structured"]),
            (True, FIELDS_LIMIT, {}),
        )

    @patch("tools.webextrator_client.requests.request")
    def test_transport_status_codes_and_no_replay(self, request):
        for status, code in (
            (422, "antibot_blocked"),
            (429, "rate_limited"),
            (502, "browser_unavailable"),
            (504, "timeout"),
        ):
            request.reset_mock()
            request.return_value = http(
                status,
                {
                    "trace_id": TRACE,
                    "error": {"code": code, "message": "private fixture-key"},
                },
            )
            with (
                self.subTest(status=status),
                self.assertRaisesRegex(
                    WebExtratorError, f"HTTP {status}.*{code}"
                ) as captured,
            ):
                self.client.extract(SOURCE, "general")
            self.assertIn(TRACE, str(captured.exception))
            self.assertNotIn("fixture-key", str(captured.exception))
            request.assert_called_once()
        request.reset_mock()
        request.side_effect = requests.Timeout("secret")
        with self.assertRaisesRegex(WebExtratorError, "original record"):
            self.client.render(SOURCE)
        request.assert_called_once()

    @patch("tools.webextrator_client.requests.request")
    def test_credential_check_uses_only_read_only_catalog(self, request):
        request.return_value = http(200, {"data": [{"id": "fixture"}]})
        self.client.validate()
        self.assertEqual(
            request.call_args.args, ("GET", "https://api.acedata.cloud/v1/models")
        )
        self.assertNotIn("json", request.call_args.kwargs)
