from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.webextrator_client import WebExtratorClient


def client_for(tool: Tool) -> WebExtratorClient:
    return WebExtratorClient(tool.runtime.credentials.get("acedata_bearer_token"))


def as_messages(tool: Tool, result: dict) -> Generator[ToolInvokeMessage, None, None]:
    yield tool.create_text_message(f"WebExtrator task status: {result['status']}.")
    for name, value in result.items():
        yield tool.create_variable_message(name, value)
