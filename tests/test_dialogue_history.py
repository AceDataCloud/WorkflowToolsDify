import json
import unittest
from unittest.mock import patch

import requests

from tools.dialogue_client import API_URL, MAX_TEXT, DialogueHistory


class Reply:
    def __init__(self, value=None, status=200, raw=None):
        self.body = json.dumps(value).encode() if raw is None else raw
        self.status_code = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def iter_content(self, chunk_size):
        yield self.body


class DialogueHistoryTests(unittest.TestCase):
    def setUp(self):
        self.client = DialogueHistory("unit-test-key")

    @patch("tools.dialogue_client.requests.post")
    def test_paginated_summaries_only(self, post):
        post.return_value = Reply(
            {
                "items": [
                    {
                        "id": "session-1",
                        "title": "Synthetic",
                        "messages": ["private"],
                        "share_id": "token",
                    }
                ],
                "total": 42,
            }
        )
        result = self.client.list(offset=3, limit=2)
        self.assertEqual(result["total"], 42)
        self.assertEqual(
            result["items"],
            [
                {
                    "conversation_id": "session-1",
                    "title": "Synthetic",
                    "model": "",
                    "model_group": "",
                    "updated_at": 0,
                }
            ],
        )
        post.assert_called_once()
        self.assertEqual(post.call_args.args, (API_URL,))
        self.assertEqual(
            post.call_args.kwargs["json"],
            {"action": "retrieve_batch", "offset": 3, "limit": 2},
        )
        self.assertIs(post.call_args.kwargs["allow_redirects"], False)

    @patch("tools.dialogue_client.requests.post")
    def test_explicit_owned_history_filters_messages(self, post):
        post.return_value = Reply(
            {
                "id": "session-1",
                "user_id": "unit-test-user",
                "messages": [
                    {"role": "system", "content": "system-only"},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Question"},
                            {"type": "file_url", "url": "private"},
                        ],
                    },
                    {"role": "assistant", "content": "Reply"},
                    {"role": "tool", "content": "tool-only"},
                ],
                "share_id": "private-share",
            }
        )
        result = self.client.get("session-1")
        self.assertEqual(
            result["messages"],
            [
                {"role": "user", "text": "Question"},
                {"role": "assistant", "text": "Reply"},
            ],
        )
        self.assertNotIn("user_id", result)
        self.assertNotIn("share_id", result)
        self.assertFalse(result["truncated"])
        self.assertEqual(
            post.call_args.kwargs["json"], {"action": "retrieve", "id": "session-1"}
        )

    @patch("tools.dialogue_client.requests.post")
    def test_transcript_bound_preserves_order(self, post):
        post.return_value = Reply(
            {
                "id": "session-1",
                "user_id": "unit-test-user",
                "messages": [
                    {"role": "user", "content": f"Turn {n}"} for n in range(20)
                ]
                + [{"role": "assistant", "content": "x" * (MAX_TEXT + 1)}],
            }
        )
        result = self.client.get("session-1")
        self.assertEqual(len(result["messages"]), 20)
        self.assertEqual(result["messages"][0]["text"], "Turn 1")
        self.assertEqual(len(result["messages"][-1]["text"]), MAX_TEXT)
        self.assertTrue(result["truncated"])

    @patch("tools.dialogue_client.requests.post")
    def test_bad_arguments_are_rejected_before_io(self, post):
        for offset, limit in [
            (-1, 1),
            (10001, 1),
            (0, 0),
            (0, 21),
            (0, 1.5),
            (0, True),
        ]:
            with (
                self.subTest(offset=offset, limit=limit),
                self.assertRaises(RuntimeError),
            ):
                self.client.list(offset, limit)
        with self.assertRaisesRegex(RuntimeError, "saved conversation ID"):
            self.client.get("not/a/conversation")
        post.assert_not_called()

    @patch("tools.dialogue_client.requests.post")
    def test_no_output_from_mismatched_or_unowned_conversation(self, post):
        for value in [
            {"id": "wrong", "user_id": "unit-test-user", "messages": []},
            {"id": "session-1", "messages": []},
            {"id": "session-1", "user_id": "unit-test-user"},
        ]:
            post.return_value = Reply(value)
            with self.assertRaisesRegex(RuntimeError, "owned conversation"):
                self.client.get("session-1")

    @patch("tools.dialogue_client.requests.post")
    def test_error_bodies_and_transport_exceptions_are_sanitized(self, post):
        for code, error in [
            (302, "could not return"),
            (401, "key is invalid"),
            (403, "cannot access"),
            (404, "not found"),
            (429, "rate limit"),
        ]:
            with self.subTest(code=code):
                post.reset_mock()
                post.return_value = Reply({"secret": "unit-test-key"}, code)
                with self.assertRaisesRegex(RuntimeError, error) as raised:
                    self.client.get("session-1")
                self.assertNotIn("unit-test-key", str(raised.exception))
                post.assert_called_once()
        post.side_effect = requests.Timeout("unit-test-key")
        with self.assertRaisesRegex(RuntimeError, "Could not read") as raised:
            self.client.get("session-1")
        self.assertNotIn("unit-test-key", str(raised.exception))

    @patch("tools.dialogue_client.requests.post", return_value=Reply(raw=b"bad JSON"))
    def test_non_json_error_is_sanitized(self, _post):
        with self.assertRaisesRegex(RuntimeError, "invalid response"):
            self.client.list(0, 1)
