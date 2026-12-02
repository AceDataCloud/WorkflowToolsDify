from urllib.parse import urlsplit

import requests

API = "https://api.acedata.cloud"


class ShortURLRequestError(RuntimeError):
    pass


def web_url(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("Enter an absolute HTTP or HTTPS URL.")
    value = value.strip()
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("The URL contains an invalid space or control character.")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise ValueError("Enter an absolute HTTP or HTTPS URL.") from None
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or "\\" in parsed.netloc
        or parsed.username is not None
        or port == 0
    ):
        raise ValueError(
            "Enter an absolute HTTP or HTTPS URL without embedded credentials."
        )
    return value


class ShortURLClient:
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
                timeout=(4, 20),
                allow_redirects=False,
                **kwargs,
            )
        except requests.RequestException:
            raise ShortURLRequestError(
                "Could not reach the Ace Data Cloud API."
            ) from None
        if response.status_code == 429:
            raise ShortURLRequestError(
                "Ace Data Cloud rate limit reached. Try again later."
            )
        if response.status_code in {401, 403}:
            raise ShortURLRequestError(
                "The Ace Data Cloud API key was rejected. Check its access."
            )
        if response.status_code != 200:
            raise ShortURLRequestError(
                f"Ace Data Cloud returned HTTP {response.status_code}."
            )
        try:
            payload = response.json()
        except ValueError:
            raise ShortURLRequestError(
                "Ace Data Cloud returned invalid JSON."
            ) from None
        if not isinstance(payload, dict):
            raise ShortURLRequestError(
                "Ace Data Cloud returned an unexpected response."
            )
        return payload

    def validate(self) -> None:
        if not isinstance(self._request("GET", "/v1/models").get("data"), list):
            raise ShortURLRequestError("The API key could not read the model catalog.")

    def shorten(self, value: object) -> str:
        payload = self._request("POST", "/shorturl", json={"content": web_url(value)})
        data = payload.get("data")
        if payload.get("success") is not True or not isinstance(data, dict):
            raise ShortURLRequestError("Ace Data Cloud did not return a short link.")
        try:
            return web_url(data.get("url"))
        except (TypeError, ValueError):
            raise ShortURLRequestError(
                "Ace Data Cloud did not return a valid short link."
            ) from None
