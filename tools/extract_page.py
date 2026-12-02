from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.webextrator_runtime import as_messages, client_for


class ExtractPageTool(Tool):
    def _invoke(
        self, tool_parameters: dict
    ) -> Generator[ToolInvokeMessage, None, None]:
        result = client_for(self).extract(
            tool_parameters.get("url"), tool_parameters.get("content_type", "general")
        )
        yield from as_messages(self, result)
