from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.dialogue_client import DialogueHistory


class ListConversations(Tool):
    def _invoke(
        self, tool_parameters: dict
    ) -> Generator[ToolInvokeMessage, None, None]:
        result = DialogueHistory(
            self.runtime.credentials.get("acedata_bearer_token")
        ).list(
            offset=tool_parameters.get("offset", 0),
            limit=tool_parameters.get("limit", 10),
        )
        for field, value in result.items():
            yield self.create_variable_message(field, value)
