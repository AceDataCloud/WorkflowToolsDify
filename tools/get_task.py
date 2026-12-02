from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.webextrator_runtime import as_messages, client_for


class GetTaskTool(Tool):
    def _invoke(
        self, tool_parameters: dict
    ) -> Generator[ToolInvokeMessage, None, None]:
        result = client_for(self).get_task(
            tool_parameters.get("lookup", "id"),
            tool_parameters.get("reference"),
            tool_parameters.get("wait_seconds", "0"),
        )
        yield from as_messages(self, result)
