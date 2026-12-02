# Ace Workflow Tools for Dify

Configure one Ace Data Cloud General application key to use eight native tools in five workflow areas. Each tool retains its own inputs and outputs.

| Area | Native tools | Result |
| --- | --- | --- |
| Short URL | Shorten URL | One shortened redirect link |
| Localization | Localize Text or JSON | Translated text or the original JSON structure with translated string values and preserved placeholders |
| WebExtrator | Extract Page, Render Page, Get Original Task | Bounded page data, inert HTML, and results from an original task ID or trace ID |
| AI Dialogue History | List Saved Conversations, Read Saved Conversation | Paginated summaries or bounded visible user and assistant text |
| Gemini Document Fields | Extract Typed Document Fields | Typed fields and null values from inline PDF, PNG or JPEG bytes |

## Setup

1. Install the plugin in Dify 1.17.1 or later.
   Network connection: the Dify server needs outbound HTTPS access to `api.acedata.cloud`.
2. Sign in to [Ace Data Cloud Applications](https://platform.acedata.cloud/console/applications) and open **General Application**. If the application card has no key, select **Create API Key** to create its default key, then copy it. To create an additional restricted key, use **Manage Keys → Create**.
3. Open **Ace Workflow Tools** under Tools and paste the raw key. Choose a key with access to the operations you intend to use and the read-only model catalog. Credential validation reads this catalog.
4. Add a tool or import a [workflow example](https://github.com/AceDataCloud/WorkflowToolsDify/tree/main/examples). Choose your credential in each draft before using it.

Short URL creates one link from an authorized HTTP or HTTPS destination. Localization translates text or JSON while preserving supported placeholders. Gemini Document Fields accepts up to 4 MiB of decoded inline bytes and 1–12 named fields with explicit types. Use the workflow output as structured data.

WebExtrator accepts an authorized public URL. Create or render once, then use its original task ID or trace ID to read the result. A pending result may be queried again by the same reference. Extraction and rendering may be billed. Request failures are surfaced so that users can check the original request record before deciding whether to submit again.

Saved dialogue tools provide an authenticated, read-only view. Transcript outputs include visible user and assistant text. Separate workspace access and API key permissions control who can use the tools.

Use only the services you intend to call and check current usage terms in your Ace account. Each potentially billed tool invocation submits at most one creation, translation, extraction, rendering or model request. Workflow examples keep automatic node retry disabled.

[Privacy](PRIVACY.md) · [Source and issues](https://github.com/AceDataCloud/WorkflowToolsDify)
