from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.localization_client import LocalizationClient


class LocalizeTool(Tool):
    def _invoke(
        self, tool_parameters: dict
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = LocalizationClient(
            self.runtime.credentials.get("acedata_bearer_token")
        )
        locale = tool_parameters.get("locale")
        content = client.translate(
            tool_parameters.get("content"), tool_parameters.get("format"), locale
        )
        yield self.create_text_message(content)
        yield self.create_variable_message("localized_content", content)
        yield self.create_variable_message("locale", locale)
