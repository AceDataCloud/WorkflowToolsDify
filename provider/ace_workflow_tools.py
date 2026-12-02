from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from tools.shorturl_client import ShortURLClient, ShortURLRequestError


class AceWorkflowToolsProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict) -> None:
        try:
            ShortURLClient(credentials.get("acedata_bearer_token")).validate()
        except (ShortURLRequestError, TypeError, ValueError) as error:
            raise ToolProviderCredentialValidationError(str(error)) from None
