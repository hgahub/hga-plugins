# HGA App Review privacy policy

Effective December 15, 2026 · Desktop editions 1.0.2 and 1.0.3 · Heizer Gábor

HGA App Review helps developers inspect their own Git checkout. The package has no developer backend, analytics, advertising, account, remote MCP server or automatic upload. I do not receive or sell your review data. Running locally still involves your desktop assistant and any external tools you choose.

## What is processed

- **Desktop assistant.** Your instructions, file contents the assistant reads, paths, command results, excerpts and findings can enter the conversation and be sent to the configured model provider, including OpenAI. Your host, workspace settings and provider policies govern that processing, logging and retention. See [OpenAI's privacy policy](https://openai.com/policies/privacy-policy/). The skill directs the assistant to use a local reader that masks recognized patterns before returning snippets. It cannot prevent independent file reads by the host or detect every secret. Restrict workspace access and use a sanitized checkout. Local execution alone cannot guarantee offline operation.
- **Default scan.** Python and Git inspect tracked working files, index, history, repository identity, commit and local tool metadata needed for the review. The default Desktop scanner initiates no web requests or analyzer probes. Git configuration, helpers, partial clones and the host environment can have their own network behavior. Use a trusted, complete local clone.
- **Local output.** JSON and self-contained HTML can include repository and commit identifiers, file paths and line numbers, code excerpts, command output, dates, dependency details, URLs, findings and comparisons with earlier reports. Masking is best effort. Treat reports as private and inspect them before sharing. Local publication never submits to a registry, app store or directory.

## Optional processing you control

Decline any optional step. The corresponding checks can remain unassessed. Approve each analyzer before even checking its version. The scanner uses a temporary copy of tracked files for analyzer scans.

- **OSV-Scanner** can send package names, ecosystems, versions and commit identifiers to OSV.dev and contact dependency services for resolution. Private dependency names may identify a project. Decline it for confidential dependencies.
- **Gitleaks or Betterleaks** inspect file contents locally for secrets. **Syft** inventories components locally with its update check disabled. These scans require no external service from HGA. Installed binaries, their configuration and versions are outside HGA's control. They inherit local permissions and may have their own networking or logs.
- **Tests, builds and benchmarks** execute project code with local privileges. Commands can modify files, access environment credentials or send arbitrary data to third parties such as package registries. Review the exact command and its dependencies first. Use an isolated environment without credentials or decline.
- **Web research** sends an approved public-purpose query to the host's search service and requests to sites visited. Network services can receive connection metadata such as an IP address. Keep private identifiers, code and findings out of queries.
- **Optional health observation** sends one HTTP GET to the approved local test port at 127.0.0.1/health. The helper records status, time, port and report and checkout hashes, without storing response headers or body. Use only a synthetic, isolated instance. The service may log the request or contact other systems.

## Retention, deletion and contact

Reports remain under `.hga/app-review/` until you delete them. Remove the private scratch directory containing scans, notes, receipts and observations when finished. Observation validity expires after one hour, which does not delete the file. Temporary analyzer copies are removed on normal exit. Check temporary storage after interruptions. Keep artifacts out of Git and synced folders unless you intend to share them. Deleting local files does not remove backups, shared copies, host conversations or third-party logs. Manage those through their respective providers.

For support, privacy questions or deletion requests email [hga.posta@gmail.com](mailto:hga.posta@gmail.com). Include only a minimal sanitized description. I use messages and your email address to respond, and retain them only as needed for support or legal obligations. Never send secrets, private code or raw reports.
