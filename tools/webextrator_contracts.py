import json
import re
from ipaddress import ip_address
from urllib.parse import urlsplit

FIELDS_LIMIT = 20000
REFERENCE = re.compile(r"[A-Za-z0-9._:-]{1,256}\Z")
HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
RESTRICTED_SUFFIXES = {"localhost", "local", "internal", "test", "onion"}
KNOWN_ERRORS = {
    "antibot_blocked",
    "api_error",
    "bad_request",
    "blocked_url",
    "browser_unavailable",
    "invalid_url",
    "invalid_token",
    "rate_limited",
    "ssrf_blocked",
    "timeout",
    "too_many_requests",
    "unauthorized",
    "unsupported_url",
}
KINDS = {"extract", "render"}


def public_url(value: object) -> str:
    message = "Enter a public HTTP or HTTPS webpage URL using a DNS hostname without credentials."
    if not isinstance(value, str):
        raise TypeError(message)
    url = value.strip()
    if (
        not url
        or len(url) > 4096
        or "\\" in url
        or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url)
    ):
        raise ValueError(message)
    try:
        parsed = urlsplit(url)
        host = (
            (parsed.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
        )
        labels = host.split(".")
        port = parsed.port
    except (ValueError, UnicodeError):
        raise ValueError(message) from None
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.username is not None
        or port == 0
    ):
        raise ValueError(message)
    try:
        ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError(message)
    if (
        len(labels) < 2
        or len(host) > 253
        or not all(HOST_LABEL.fullmatch(label) for label in labels)
        or labels[-1] in RESTRICTED_SUFFIXES
        or host == "home.arpa"
        or host.endswith(".home.arpa")
        or labels[-1].isdigit()
        or re.fullmatch(r"0x[0-9a-f]+", labels[-1])
    ):
        raise ValueError(message)
    return url


def reference(value: object) -> str:
    if not isinstance(value, str) or not REFERENCE.fullmatch(value.strip()):
        raise ValueError("Enter the original task ID or trace ID.")
    return value.strip()


def short_error(value: object, fallback: str) -> str:
    error = value.get("error") if isinstance(value, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    return code if isinstance(code, str) and code in KNOWN_ERRORS else fallback


def blank_result(
    status: str, task_id: str = "", trace_id: str = "", kind: str = ""
) -> dict:
    return {
        "status": status,
        "task_id": task_id,
        "trace_id": trace_id,
        "kind": kind,
        "source_url": "",
        "final_url": "",
        "title": "",
        "description": "",
        "content_type": "",
        "markdown": "",
        "rendered_text": "",
        "rendered_html": "",
        "page_http_status": 0,
        "structured": {},
        "truncated": False,
        "error_code": "",
    }


def result_page(result: dict, data: object) -> dict:
    if not isinstance(data, dict) or data.get("kind") != result["kind"]:
        raise ValueError("The page result did not match the original operation.")
    source = public_url(data.get("url"))
    final = public_url(data.get("finalUrl") or source)
    result.update(source_url=source, final_url=final)
    if data.get("blocked") is True:
        result.update(status="failed", error_code="antibot_blocked")
        return result
    page_status = data.get("status")
    if type(page_status) is int and 100 <= page_status <= 599:
        result["page_http_status"] = page_status
        if page_status >= 400:
            result.update(status="failed", error_code="page_http_error")
            return result
    fields = {"title": ("title", 512), "description": ("description", 2048)}
    if result["kind"] == "extract":
        fields.update(
            content_type=("contentType", 32), markdown=("markdown", FIELDS_LIMIT)
        )
        structured = data.get("structured")
        if isinstance(structured, dict):
            try:
                encoded = json.dumps(
                    structured,
                    ensure_ascii=False,
                    allow_nan=False,
                    separators=(",", ":"),
                )
            except (TypeError, ValueError, RecursionError):
                raise ValueError(
                    "WebExtrator returned invalid structured page data."
                ) from None
            if len(encoded) <= FIELDS_LIMIT:
                result["structured"] = structured
            else:
                result["truncated"] = True
        if not result["structured"] and not (
            isinstance(data.get("markdown"), str) and data["markdown"].strip()
        ):
            result.update(status="failed", error_code="empty_page")
    else:
        fields.update(
            rendered_text=("text", FIELDS_LIMIT), rendered_html=("html", FIELDS_LIMIT)
        )
        if not any(
            isinstance(data.get(key), str) and data[key].strip()
            for key in ("text", "html")
        ):
            result.update(status="failed", error_code="empty_page")
    for key, (original, maximum) in fields.items():
        field = data.get(original)
        if isinstance(field, str):
            result[key] = field[:maximum]
            result["truncated"] = result["truncated"] or len(field) > maximum
    return result


def submission_result(value: dict, kind: str) -> dict:
    if value.get("success") is not True:
        raise ValueError("WebExtrator did not confirm the original request.")
    task_id, trace_id = (
        reference(value.get("task_id")),
        reference(value.get("trace_id")),
    )
    if value.get("data") is None:
        return blank_result("pending", task_id, trace_id, kind)
    return result_page(
        blank_result("completed", task_id, trace_id, kind), value["data"]
    )


def task_result(value: dict, lookup: str, expected: str) -> dict:
    record = value.get("task") if "task" in value else value
    if record is None or record == {}:
        return blank_result("unresolved")
    if not isinstance(record, dict):
        raise TypeError("WebExtrator returned an invalid original task.")
    task_id, trace_id = reference(record.get("id")), reference(record.get("trace_id"))
    kind = record.get("type")
    if (task_id if lookup == "id" else trace_id) != expected or kind not in KINDS:
        raise ValueError("The response did not match the requested original task.")
    response = record.get("response")
    if response is None or response == {}:
        if record.get("finished_at"):
            raise ValueError("The original task ended without a usable result.")
        return blank_result("pending", task_id, trace_id, kind)
    if not isinstance(response, dict):
        raise TypeError("WebExtrator returned an invalid original result.")
    envelopes = [response]
    nested = response.get("data")
    if (
        response.get("success") is True
        and isinstance(nested, dict)
        and "success" in nested
    ):
        envelopes.append(nested)
    for envelope in envelopes:
        for key, identity in (("task_id", task_id), ("trace_id", trace_id)):
            if key in envelope and envelope[key] != identity:
                raise ValueError(
                    "The terminal response did not match the requested original task."
                )
    response = envelopes[-1]
    if response.get("success") is False:
        return {
            **blank_result("failed", task_id, trace_id, kind),
            "error_code": short_error(response, "task_failed"),
        }
    data = response.get("data") if response.get("success") is True else response
    return result_page(blank_result("completed", task_id, trace_id, kind), data)
