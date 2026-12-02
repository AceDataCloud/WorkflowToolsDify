from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.shorturl_client import ShortURLClient


class ShortenURLTool(Tool):
    def _invoke(
        self, tool_parameters: dict
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = ShortURLClient(self.runtime.credentials.get("acedata_bearer_token"))
        url = client.shorten(tool_parameters.get("url"))
        yield self.create_text_message(url)
        yield self.create_variable_message("short_url", url)
