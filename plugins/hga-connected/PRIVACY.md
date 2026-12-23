# HGA Connected privacy and support

December 19, 2026 · [HGA](https://hga.duumbi.dev/)

Gábor Heizer is the controller for HGA Connected and its support mailbox.
Contact [hga.posta@gmail.com](mailto:hga.posta@gmail.com) for help, a copy
of the applicable safeguards, corrections or privacy requests.

## What happens when you use a tool

Your client chooses the tool name, public identifiers, filters and pagination.
It sends these with protocol metadata to `https://mcp.duumbi.dev/mcp`.
Check the arguments before approving a call. Even a valid search term can
contain private information. Never supply source code, local paths, credentials,
private metrics, unpublished reports or personal identifiers.

Cloudflare hosts the Pages gateway and the private evidence Worker. It processes
the connection IP, headers, request body and response. The gateway forwards MCP
requests to the Worker. Only approved public studies, test patterns and their
sources are available. The application does not open links, publish content,
profile users, sell data or use advertising analytics.

Use is voluntary. The connection and protocol data are necessary to answer
a call. Without them the remote lookup cannot work. No HGA account, sign-in,
cookies or local executor are required. The offline Desktop edition works
independently. HGA makes no automated decisions with legal or similarly
significant effects on individuals.

## Purposes and legal bases

Where the [GDPR](https://eur-lex.europa.eu/eli/reg/2016/679/oj) applies,
HGA relies on legitimate interests (Article 6(1)(f)) to deliver requested
public lookups, protect availability against excessive traffic and respond
to voluntary support and correction requests. The Worker uses the connection
IP for a per-location quota of approximately 60 POSTs per minute. A client
service may share an address across users, so another user's activity may
temporarily limit your access. HGA handles statutory privacy requests to
meet its legal obligations (Article 6(1)(c)).

## Recipients and international transfers

- Cloudflare acts as a processor for customer data it handles on HGA's
  behalf under its [Data Processing Addendum](https://www.cloudflare.com/cloudflare-customer-dpa/).
  This can involve [subprocessors](https://www.cloudflare.com/gdpr/subprocessors/)
  and processing outside the EEA, including in the United States. Depending on
  the transfer, Cloudflare describes reliance on an applicable adequacy decision
  (including the EU-US Data Privacy Framework for covered US recipients) or
  EU Standard Contractual Clauses with additional measures where needed.
  See [Cloudflare's transfer information](https://www.cloudflare.com/trust-hub/gdpr/)
  and its [privacy policy](https://www.cloudflare.com/privacypolicy/) for processing
  for its own purposes.
- Your host, such as ChatGPT or Codex, processes prompts, calls and answers
  under its own settings and [privacy policy](https://openai.com/policies/privacy-policy/).
  Opening a citation contacts the linked provider, usually
  [GitHub](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
- Email support uses [Google's email service](https://policies.google.com/privacy).
  Email may be processed internationally. See [Google's transfer frameworks](https://policies.google.com/privacy/frameworks).
  Include only a public study ID and a brief description. Public
  [GitHub issues](https://github.com/hgahub/hga-plugins/issues) can remain
  accessible indefinitely. Keep personal data out of issues.

## Retention

- HGA processes MCP requests in memory, sets `no-store` on application
  responses and keeps no application request history, IP logs, personal
  profiles or conversation copies. Production operators must not stream live
  request logs on either [Pages](https://developers.cloudflare.com/pages/functions/debugging-and-logging/)
  or the Worker. Worker logs, traces and Logpush are disabled.
- The [60-second quota window](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/)
  describes counting only. Cloudflare's [metrics view](https://developers.cloudflare.com/workers/observability/metrics-and-analytics/)
  can cover 32 days. Cloudflare retains [administrative audit events](https://developers.cloudflare.com/fundamentals/account/account-security/audit-logs/)
  for 18 months. These concern account changes. Other network, security and
  legal retention depends on Cloudflare's policies. HGA cannot guarantee a
  deletion date across provider systems.
- For email, HGA uses your address and message to resolve the request. HGA
  deletes correspondence when no longer needed to handle the case and related
  follow-up, except where a legal duty or a specific legal claim requires
  longer retention. Request deletion by contacting the address above.

## Your choices

**You can object to processing based on legitimate interests at any time
on grounds relating to your situation.** Email the controller above.
Where applicable you may request access, correction, erasure, restriction
or portability and complain to your local supervisory authority, including
[Hungary's NAIH](https://naih.hu/about-the-authority/how-to-make-a-complaint).

Decline a call, disconnect or remove the plugin to stop future requests.
Manage chat history through your host. Disconnecting does not erase existing
conversations or provider logs. HGA cannot retrieve a past call by IP from
an application history it does not keep.
