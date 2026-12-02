from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.webextrator_runtime import as_messages, client_for


class RenderPageTool(Tool):
    def _invoke(
        self, tool_parameters: dict
    ) -> Generator[ToolInvokeMessage, None, None]:
        yield from as_messages(
            self, client_for(self).render(tool_parameters.get("url"))
        )
