from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.dialogue_client import DialogueHistory


class GetConversation(Tool):
    def _invoke(
        self, tool_parameters: dict
    ) -> Generator[ToolInvokeMessage, None, None]:
        result = DialogueHistory(
            self.runtime.credentials.get("acedata_bearer_token")
        ).get(tool_parameters.get("conversation_id"))
        for field, value in result.items():
            yield self.create_variable_message(field, value)
