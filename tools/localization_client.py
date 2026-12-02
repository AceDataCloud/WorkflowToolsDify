import requests

from tools.localization_content import LocalizationContent

API = "https://api.acedata.cloud"
LOCALES = (
    "en",
    "de",
    "pt",
    "es",
    "fr",
    "zh-CN",
    "zh-TW",
    "it",
    "ko",
    "ja",
    "ru",
    "pl",
    "fi",
    "sv",
    "el",
    "uk",
    "ar",
    "sr",
)


class LocalizationError(RuntimeError):
    pass


class LocalizationClient:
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
                timeout=(4, 45),
                allow_redirects=False,
                **kwargs,
            )
        except requests.RequestException:
            raise LocalizationError(
                "The request could not be confirmed. Check the original request history."
            ) from None
        if response.status_code == 429:
            raise LocalizationError(
                "Ace Data Cloud rate limit reached. Try again later."
            )
        if response.status_code in {401, 403}:
            raise LocalizationError(
                "The Ace Data Cloud API key was rejected. Check its access."
            )
        if response.status_code != 200:
            raise LocalizationError(
                f"Ace Data Cloud returned HTTP {response.status_code}. Check the original request history."
            )
        try:
            payload = response.json()
        except ValueError:
            raise LocalizationError("Ace Data Cloud returned invalid JSON.") from None
        if not isinstance(payload, dict):
            raise LocalizationError("Ace Data Cloud returned an unexpected response.")
        return payload

    def validate(self) -> None:
        if not isinstance(self._request("GET", "/v1/models").get("data"), list):
            raise LocalizationError("The API key could not read the model catalog.")

    def translate(self, value: object, format_name: object, locale: object) -> str:
        if locale not in LOCALES:
            raise ValueError("Choose a supported target locale.")
        content = LocalizationContent(value, format_name)
        payload = self._request(
            "POST",
            "/localization/translate",
            json={
                "input": content.messages,
                "locale": locale,
                "extension": "json",
                "model": "gpt-3.5",
            },
        )
        if payload.get("success") is False or payload.get("locale") != locale:
            raise LocalizationError(
                "The translation response did not match the requested locale."
            )
        return content.restore(payload.get("data"))
