# hga-plugins

The `hga-plugins` marketplace offers HGA for local development in Claude Code and Codex.
[HGA Connected](#hga-connected-for-codex) adds public evidence lookups as a separate Codex plugin.

> The panes are experimental: they use Claude Code's mod API, which is in early access and may change between
> releases, and the plugin's [versioning](plugins/hga/README.md#versioning-and-stability) does not cover them. Checked
> with Claude Code 2.1.325 and 2.1.309 (desktop app) and 2.1.327 (CLI validation and pane tests): see the [compatibility table](plugins/hga/README.md#compatibility).

## Install

```
claude plugin marketplace add hgahub/hga-plugins#stable
claude plugin install hga@hga-plugins
```

Then run [`/hga:init quick`](plugins/hga/skills/init/SKILL.md) in Claude Code: a local knowledge base with the
defaults (status labels, GitHub comments, local review), after at most two questions. `/hga:init` changes any of
it later and offers the choices `quick` skipped. Update with `claude plugin update hga@hga-plugins`, then
`/reload-plugins` (or a new session): `#stable` follows the releases, so an update installs the latest release.
Added the marketplace without `#stable`? [Move it once](docs/releases.md#what-an-update-installs).
Installed it under the old name, `hgahub/claude-plugins`? It keeps updating: GitHub redirects the old slug
([repository rename](docs/releases.md#repository-rename)).

### Codex

Register the marketplace once, then choose HGA, [Connected](#hga-connected-for-codex) or both.
If you already follow `stable`, run `codex plugin marketplace upgrade hga-plugins` instead.

```sh
codex plugin marketplace add hgahub/hga-plugins --ref stable
```

#### HGA for local development

For just the review workflow, see the [standalone HGA App Review Desktop test package](docs/app-review-desktop.md)
and its [privacy policy](docs/hga-app-review-privacy.md). Desktop 1.0.3 has its own version and checksum. It is not listed in the OpenAI Plugin Directory.

The planning chain (`hga:init`, `hga:knowledge`, `hga:intent`, `hga:new-issue`, `hga:triage` A–C) and
`hga:app-review` install into the Codex CLI from the same repository and branch:

```
codex plugin add hga@hga-plugins
```

Then start the quick setup from the `$` skill list: `$hga:init quick`. Codex has no slash commands for skills: pick
one from the `$` list or call it by name in plain text ("Use hga:knowledge to …"); `/hga:init` answers
"Unrecognized command". `hga:init` starts only by its command: Codex does not pick it by itself, so give it as
`$hga:init`, not as a request such as "set up hga". In HGA 1.6.0 and later, `$hga:issue` supports a [portable checklist through a draft PR](plugins/hga/skills/issue/SKILL.md#portable-runs).
On builds with [offline metrics](plugins/hga/README.md#offline-dashboard), `$hga:dashboard` writes a private HTML snapshot.
Claude Code only: the claude.ai Data dashboard, the panes and the progress band, and
triage's parallel launch (branch D); under Codex they answer in one line with the command to run in Claude Code.
Details: [Install on Codex](plugins/hga/README.md#install-on-codex) and the [compatibility
table](plugins/hga/README.md#compatibility).

**[Watch the 1-minute demo](https://youtu.be/PjG8Qn52Rk0)** to see hga take a GitHub issue from triage through
implementation, testing, and review.

**[Follow the Quickstart](https://github.com/hgahub/hga-plugins/blob/stable/docs/quickstart.md)** to install hga
and run it on a small issue in your own repository.

#### HGA Connected for Codex

Choose Connected for public release comparisons and testing ideas. It includes the
`public-evidence` skill and five read-only tools at `https://mcp.duumbi.dev/mcp`.
It works independently of `hga`. For a review of your own checkout, use `hga:app-review` above.

After [registering the marketplace](#codex), use this command once the [stable release](https://github.com/hgahub/hga-plugins/tree/stable)
includes the [Codex catalogue](.agents/plugins/marketplace.json). The HGA 1.6.0 release predates this entry.

```sh
codex plugin add hga-connected@hga-plugins
```

Use only one Connected provider in each profile. The plugin configures MCP itself.
See [verification, updates and removal](docs/connected-codex.md).

## Plugins

### hga

Takes GitHub issues from intent and triage to a reviewed pull request, with a shared, evidence-based knowledge base.

The groups below describe each skill's primary role. `/hga:init` and `/hga:dashboard` start only by their command:
Claude does not pick them by itself, and their descriptions stay out of other sessions' context. The other six can
be invoked by either the user or Claude, and the chain's skills load one another.

#### User-invoked

Entry points for setting up the plugin, starting work and inspecting results.

- [`/hga:init`](plugins/hga/skills/init/SKILL.md) — checks prerequisites and sets up the knowledge base,
  team and machine configuration;
- [`/hga:intent`](plugins/hga/skills/intent/SKILL.md) — turns a few sentences into an intent.md through
  interviewing and research, with a readiness gate;
- [`/hga:triage`](plugins/hga/skills/triage/SKILL.md) — vets and prepares issues, picks the next one and
  launches a parallel implementation session;
- [`/hga:issue`](plugins/hga/skills/issue/SKILL.md) — takes an issue through implementation, tests, PR,
  review, cleanup and a measured report; also launched by triage;
- [`/hga:dashboard`](plugins/hga/skills/dashboard/SKILL.md) — renders private issue metrics with `offline` or creates and refreshes the Claude Data dashboard;
- [`/hga:app-review`](plugins/hga/skills/app-review/SKILL.md) — reviews a checkout of your own application on
  eleven dimensions, with evidence, into an interactive report in its `.hga/app-review/` folder, and hands the
  critical findings to `/hga:intent`; no hga setup needed.

The [D.A.R.T. Recognize library](docs/recognize.md) is a local experiment for maintainers.
It lists testing hypotheses with sources and counterexamples and leaves report findings unchanged.

#### Model-invoked

Helpers Claude can use within a workflow. You can also invoke either command directly.

- [`/hga:new-issue`](plugins/hga/skills/new-issue/SKILL.md) — turns an approved intent into a GitHub issue
  and puts it on the board, as part of the intent workflow or on its own;
- [`/hga:knowledge`](plugins/hga/skills/knowledge/SKILL.md) — reads and writes the shared knowledge base,
  with dates and sources, whenever context or verified findings need to be kept.

#### Panes

Commands that toggle live views of the workflows.

- [`/intent-pane`](plugins/hga/README.md#intent-pane-and-progress-band) — the intent's stations and coverage;
- [`/issue-pane`](plugins/hga/README.md#issue-pane) — the running issue's steps;
- [`/triage-pane`](plugins/hga/README.md#triage-panel) — the repository's triage dashboard.

The progress band above the prompt appears automatically while an intent is running.

GitHub is required; Slack, a GitHub project board and a review bot are optional. Details:
[plugins/hga/README.md](plugins/hga/README.md).

## Contributing

Open an issue rather than a pull request. Development, checks and releases: [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
