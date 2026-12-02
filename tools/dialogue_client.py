import json
import re
from typing import Any

import requests

API_URL = "https://api.acedata.cloud/aichat2/conversations"
RESPONSE_LIMIT = 8 * 1024 * 1024
MAX_MESSAGES = 20
MAX_TEXT = 4000
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}\Z")
STATUS_ERRORS = {
    400: "Ace API rejected the request or the application key does not have AI Dialogue access.",
    401: "The Ace application key is invalid.",
    403: "The Ace application key cannot access this conversation.",
    404: "The Ace conversation was not found.",
    429: "Ace API rate limit reached. Try again later.",
}


def integer(value: Any, label: str, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
        valid = (
            not isinstance(value, bool)
            and float(value) == number
            and minimum <= number <= maximum
        )
    except (TypeError, ValueError, OverflowError):
        valid = False
    if not valid:
        raise RuntimeError(f"{label} must be an integer from {minimum} to {maximum}.")
    return number


def conversation_id(value: Any) -> str:
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise RuntimeError(
            "Supply the saved conversation ID returned by Ace AI Dialogue."
        )
    return value


def short_string(value: Any, maximum: int) -> str:
    return value[:maximum] if isinstance(value, str) else ""


def summary(data: dict) -> dict:
    updated = data.get("updated_at")
    return {
        "conversation_id": conversation_id(data.get("id")),
        "title": short_string(data.get("title"), 256),
        "model": short_string(data.get("model"), 256),
        "model_group": short_string(data.get("model_group"), 64),
        "updated_at": updated if type(updated) is int and updated >= 0 else 0,
    }


def visible_message(message: Any) -> tuple[str, str] | None:
    if not isinstance(message, dict) or message.get("role") not in (
        "user",
        "assistant",
    ):
        return None
    content = message.get("content")
    if isinstance(content, list):
        content = "\n".join(
            part["text"]
            for part in content
            if isinstance(part, dict)
            and part.get("type") == "text"
            and isinstance(part.get("text"), str)
        )
    if isinstance(content, str) and content:
        return message["role"], content
    return None


class DialogueHistory:
    def __init__(self, token: Any):
        token = token.strip() if isinstance(token, str) else ""
        if not token or any(char.isspace() for char in token):
            raise RuntimeError("Enter an Ace application key without a Bearer prefix.")
        self.token = token

    def _read(self, body: dict) -> dict:
        try:
            with requests.post(
                API_URL,
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Accept": "application/json",
                },
                json=body,
                timeout=(4, 12),
                allow_redirects=False,
                stream=True,
            ) as response:
                if response.status_code != 200:
                    raise RuntimeError(
                        STATUS_ERRORS.get(
                            response.status_code,
                            "Ace AI Dialogue could not return the result.",
                        )
                    )
                raw = bytearray()
                for chunk in response.iter_content(chunk_size=65536):
                    raw.extend(chunk)
                    if len(raw) > RESPONSE_LIMIT:
                        raise RuntimeError(
                            "Saved conversation response exceeds the workflow size limit."
                        )
        except requests.RequestException:
            raise RuntimeError(
                "Could not read the conversation from Ace AI Dialogue."
            ) from None
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            raise RuntimeError(
                "Ace AI Dialogue returned an invalid response."
            ) from None
        if isinstance(data, dict):
            return data
        raise RuntimeError("Ace AI Dialogue returned an invalid response.")

    def list(self, offset: Any, limit: Any) -> dict:
        offset = integer(offset, "Offset", 0, 10000)
        limit = integer(limit, "Limit", 1, 20)
        data = self._read(
            {"action": "retrieve_batch", "offset": offset, "limit": limit}
        )
        items, total = data.get("items"), data.get("total")
        if not isinstance(items, list) or type(total) is not int or total < 0:
            raise RuntimeError("Ace AI Dialogue returned an invalid conversation list.")
        if len(items) > limit or any(not isinstance(item, dict) for item in items):
            raise RuntimeError("Ace AI Dialogue returned an invalid conversation list.")
        return {"items": [summary(item) for item in items], "total": total}

    def get(self, value: Any) -> dict:
        requested = conversation_id(value)
        data = self._read({"action": "retrieve", "id": requested})
        if (
            data.get("id") != requested
            or not isinstance(data.get("user_id"), str)
            or not data["user_id"]
            or not isinstance(data.get("messages"), list)
        ):
            raise RuntimeError("Ace AI Dialogue did not return an owned conversation.")
        messages = [
            item
            for value in data["messages"]
            if (item := visible_message(value)) is not None
        ]
        selected = messages[-MAX_MESSAGES:]
        return {
            **summary(data),
            "messages": [
                {"role": role, "text": text[:MAX_TEXT]} for role, text in selected
            ],
            "truncated": len(messages) > MAX_MESSAGES
            or any(len(text) > MAX_TEXT for _, text in selected),
        }
