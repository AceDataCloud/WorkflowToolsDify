from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.gemini_document_client import MODEL, GeminiDocument


class ExtractFields(Tool):
    def _invoke(
        self, tool_parameters: dict
    ) -> Generator[ToolInvokeMessage, None, None]:
        result = GeminiDocument(
            self.runtime.credentials.get("acedata_bearer_token")
        ).extract(
            tool_parameters.get("document_base64"),
            tool_parameters.get("media_type", "application/pdf"),
            tool_parameters.get("field_schema"),
        )
        yield self.create_variable_message("fields", result)
        yield self.create_variable_message("model", MODEL)
