from time import monotonic, sleep

import requests

from tools.webextrator_contracts import (
    REFERENCE,
    public_url,
    reference,
    short_error,
    submission_result,
    task_result,
)

API = "https://api.acedata.cloud"


class WebExtratorError(RuntimeError):
    pass


class WebExtratorClient:
    def __init__(self, credential: object) -> None:
        if not isinstance(credential, str):
            raise TypeError("Enter an Ace Data Cloud API key.")
        token = credential.strip()
        if token.lower().startswith("bearer "):
            token = token[7:].strip()
        if (
            not token
            or token.lower() == "bearer"
            or any(ord(char) < 33 or ord(char) > 126 for char in token)
        ):
            raise ValueError("Enter an Ace Data Cloud API key.")
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }

    def _request(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = requests.request(
                method,
                API + path,
                headers=self.headers,
                timeout=(4, 25),
                allow_redirects=False,
                **kwargs,
            )
        except requests.RequestException:
            raise WebExtratorError(
                "The request could not be confirmed. Check its original record before starting another job."
            ) from None
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if response.status_code != 200:
            details = {
                401: "Check the application key.",
                403: "Check application access or the URL policy.",
                422: "The target rejected the browser request.",
                429: "The service is rate limited.",
                502: "The browser service is unavailable.",
                504: "The website operation timed out.",
            }
            trace = payload.get("trace_id") if isinstance(payload, dict) else None
            trace_label = (
                f" Original trace ID: {trace}."
                if isinstance(trace, str) and REFERENCE.fullmatch(trace)
                else ""
            )
            code = short_error(payload, f"http_{response.status_code}")
            guidance = details.get(
                response.status_code, "Check the original request record."
            )
            raise WebExtratorError(
                f"WebExtrator returned HTTP {response.status_code} ({code}). {guidance}{trace_label}"
            )
        if not isinstance(payload, dict):
            raise WebExtratorError("WebExtrator returned an invalid JSON object.")
        return payload

    def validate(self) -> None:
        if not isinstance(self._request("GET", "/v1/models").get("data"), list):
            raise WebExtratorError("The API key could not read the model catalog.")

    def extract(self, url: object, content_type: str) -> dict:
        if content_type not in ("general", "article", "product"):
            raise ValueError("Choose a supported extraction type.")
        return self._submit(
            "extract", url, expected_type=content_type, enable_llm=False
        )

    def render(self, url: object) -> dict:
        return self._submit("render", url)

    def _submit(self, kind: str, url: object, **settings) -> dict:
        payload = self._request(
            "POST",
            f"/webextrator/{kind}",
            json={
                "url": public_url(url),
                "async": False,
                "wait_until": "domcontentloaded",
                "timeout": 15,
                **settings,
            },
        )
        return submission_result(payload, kind)

    def get_task(self, lookup: str, original: object, wait: str) -> dict:
        if lookup not in ("id", "trace_id") or wait not in ("0", "10", "20"):
            raise ValueError("Choose an original reference type and wait time.")
        value = reference(original)
        deadline = monotonic() + int(wait)
        while True:
            payload = self._request(
                "POST", "/webextrator/tasks", json={"action": "retrieve", lookup: value}
            )
            result = task_result(payload, lookup, value)
            if (
                result["status"] in {"completed", "failed"}
                or monotonic() + 2 > deadline
            ):
                return result
            sleep(2)
