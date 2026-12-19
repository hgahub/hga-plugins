# HGA Connected privacy and support

Effective December 19, 2026 · Gábor Heizer · [HGA](https://hga.duumbi.dev/)

HGA Connected looks up public testing patterns and release studies at
`https://mcp.duumbi.dev/mcp`. It is independent of the offline Desktop edition.
No HGA account, cookies, sign-in or local execution are needed.

## Data sent and why

Your client sends the tool name, public identifiers, filters and pagination,
plus protocol metadata. The host chooses the arguments. Never supply source
code, local paths, credentials, private metrics, unpublished reports or personal
identifiers. Even a valid search term can contain private information.

Cloudflare hosts the gateway and Worker. It processes the connection IP address
(which may belong to a client service), request headers, request body and
response to deliver the service, enforce limits and protect the network.
The application uses the connection address for a per-location quota of
approximately 60 POSTs per minute. Shared addresses share a quota. It returns
only approved public evidence and links. It does not retrieve the linked pages,
publish content, track users, sell data or use advertising analytics.

## Retention and recipients

- HGA keeps no application request history, IP logs, personal profiles or copies
  of conversations. Calls are processed in memory. Responses use `no-store`.
  The rate limit uses a [60-second counting window](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/).
  That interval is not a deletion guarantee.
- Worker logs, traces and Logpush are disabled for the evidence Worker.
  [Cloudflare metrics](https://developers.cloudflare.com/workers/observability/metrics-and-analytics/)
  can cover 32 days. Cloudflare retains [account audit events](https://developers.cloudflare.com/fundamentals/account/account-security/audit-logs/)
  for 18 months for administrative accountability. These record management
  changes, separate from tool calls. Other security, network and legal retention
  depends on [Cloudflare's policy](https://www.cloudflare.com/privacypolicy/).
  We cannot guarantee a deletion date across all provider systems.
- Your host, such as ChatGPT or Codex, processes prompts, tool calls and answers
  under its own settings and [privacy policy](https://openai.com/policies/privacy-policy/).
  Opening a citation or support link contacts the linked provider, usually
  [GitHub](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).

## Your choices

Review the arguments before approving a call. Decline the request, disconnect
or remove the plugin to stop future calls. Manage history and deletion through
your host. Disconnecting does not erase existing conversations or provider logs.

For help, corrections or privacy requests, contact Gábor Heizer at
[hga.posta@gmail.com](mailto:hga.posta@gmail.com). Include only a public study
ID and a brief description. Support correspondence is handled separately from MCP requests.
You can ask the publisher to remove it. No fixed support mailbox deletion period is promised.
For public product questions use [GitHub Issues](https://github.com/hgahub/hga-plugins/issues).
Issues are public and can remain accessible indefinitely. Do not post personal data there.
