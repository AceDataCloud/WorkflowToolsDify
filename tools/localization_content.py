import json
import math
import re
from collections import Counter

MAX_INPUT_BYTES = 4096
MAX_MESSAGE_BYTES = 1024
PLACEHOLDER = re.compile(
    r"\{\{\s*[\w.-]+\s*\}\}|[$%]?\{[\w.-]+\}|%%|%(?:\([\w.-]+\)|\d+\$)?[sdifoxXc]"
)
SEQUENTIAL = re.compile(r"%[sdifoxXc]\Z")


def placeholder_signature(text: str) -> tuple[tuple[str, ...], Counter]:
    ordered, named = [], Counter()
    for token in PLACEHOLDER.findall(text):
        if SEQUENTIAL.fullmatch(token):
            ordered.append(token)
        else:
            named[token] += 1
    return tuple(ordered), named


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("JSON object keys must be unique.")
    return result


def finite_number(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Use finite JSON numbers.")
    return number


def parse_json(content: str) -> dict | list:
    try:
        value = json.loads(
            content,
            object_pairs_hook=unique_object,
            parse_float=finite_number,
            parse_constant=finite_number,
        )
    except (ValueError, RecursionError):
        raise ValueError(
            "Enter valid JSON with unique keys and finite numbers."
        ) from None
    if not isinstance(value, (dict, list)):
        raise TypeError("JSON format requires an object or array.")
    return value


def collect_messages(
    root: dict | list,
) -> list[tuple[dict | list, str | int, str, str]]:
    messages = []
    pending = [(root, "")]
    while pending:
        container, parent = pending.pop()
        entries = (
            container.items() if isinstance(container, dict) else enumerate(container)
        )
        for key, value in entries:
            part = str(key).replace("~", "~0").replace("/", "~1")
            path = f"{parent}/{part}"
            if isinstance(value, str) and value.strip():
                messages.append((container, key, path, value))
            elif isinstance(value, (dict, list)):
                pending.append((value, path))
    return messages


def encode_utf8(value: str) -> bytes:
    try:
        return value.encode("utf-8")
    except UnicodeError:
        raise ValueError("Enter text with valid UTF-8 characters.") from None


class LocalizationContent:
    def __init__(self, value: object, format_name: object) -> None:
        if not isinstance(value, str):
            raise TypeError("Enter text or JSON as a string.")
        if not value.strip() or len(encode_utf8(value)) > MAX_INPUT_BYTES:
            raise ValueError(
                f"Provide non-empty content up to {MAX_INPUT_BYTES} UTF-8 bytes."
            )
        self.root = None
        self.locations = []
        if format_name == "text":
            self.messages = {"/text": value}
        elif format_name == "json":
            self.root = parse_json(value)
            self.locations = collect_messages(self.root)
            self.messages = {path: message for _, _, path, message in self.locations}
        else:
            raise ValueError("Choose text or JSON format.")
        if not self.messages:
            raise ValueError("Provide at least one non-empty string to translate.")
        for path, message in self.messages.items():
            encoded = json.dumps(
                [path, message], ensure_ascii=False, separators=(",", ":")
            )
            if len(encode_utf8(encoded)) > MAX_MESSAGE_BYTES:
                raise ValueError(
                    f"Each text value and path together must fit {MAX_MESSAGE_BYTES} UTF-8 bytes."
                )

    def restore(self, translations: object) -> str:
        if (
            not isinstance(translations, dict)
            or translations.keys() != self.messages.keys()
        ):
            raise ValueError("The translation changed the expected message paths.")
        for path, original in self.messages.items():
            translated = translations[path]
            if not isinstance(translated, str) or not translated.strip():
                raise ValueError(
                    "The translation did not include a string for each message."
                )
            if placeholder_signature(translated) != placeholder_signature(original):
                raise ValueError("The translation changed a supported placeholder.")
            encode_utf8(translated)
        if self.root is None:
            return translations["/text"]
        for container, key, path, _ in self.locations:
            container[key] = translations[path]
        return json.dumps(self.root, ensure_ascii=False, indent=2, allow_nan=False)
