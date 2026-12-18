# HGA App Reviews

The home page lists curated releases. The separate sharing tool turns a local HGA schema 1 JSON report into a limited disclosure. It has no upload endpoint, account or persistent store. Only files under `public/` ship.

The separate [read-only evidence API](api/README.md) reuses the release catalogue
and provides an offline query command. It has no production route. The browser
continues to filter locally and sends no search terms to the Worker.
The [MCP service](mcp/README.md) exposes the same approved snapshot through
five read-only tools. Only local verification is complete.

## Release catalogue

Filter by app name or stable ID (case-insensitive substring), platform, exact version and review day. All filters apply together in memory. Search terms stay out of URLs and storage. Open `#release/trails-21` or `#release/trails-21/trails-20` to try the fictional examples. The second release must have a different ID and the same app, platform and evidence type (demo or editorial). Comparison uses the whole catalogue even if a version filter hides the other build. A highlighted difference may reflect missing evidence or a different sample size.

The versioned [catalogue](public/catalogue.mjs) is a reviewed static module. To add or correct a release, submit a PR with the public evidence and method, limitations, attribution and publication decision. Check that the release and build are identified correctly, that publishing is authorized, and that all identifiers are safe to publish. Never paste a private report, command output, repository path or share fragment into the module. Every byte under `public/` is downloadable. Validation cannot detect private information disguised as a valid app name.

Schema 1 uses the following closed fields. Reviewers must check the actual evidence behind PR numbers.

| Field | Contract |
| --- | --- |
| `schema`, `releases` | Exactly version 1 and an array. Bump the schema when changing semantics. |
| `app`, `name`, `id` | Stable app key, consistent public display name and permanent unique release slug. Never reuse an ID after removal. |
| `platform`, `version`, `build`, `reviewed` | Named platform, public version and build, review day in YYYY-MM-DD. Each app/platform/version/build occurs once. |
| `sourcePR`, `correctionPR` | Public HGA PR numbers. A null source always labels the entry as simulated. Null correction means none recorded. Corrections should link previous decisions in the latest PR. |
| `editorial` | Source inspection codes for trackers, export controls and logs. See the ordered choices in `observations`. |
| `publisher` | Marketing, retention, account deletion and uninstall choices from the [v2 fields](public/disclosure.mjs). Both choice groups reserve 0 for unknown. |
| `run` | One dated v2 runtime sample or null. Preserve denominators, measured zero and unmeasured nulls. |

Review the allowlist and run preflight before deployment. The validator rejects extra fields, badges, invalid references, contradictory identifiers and invalid measurements. No independent verification status is inferred. Corrections use an optional email draft containing only the public release ID. Remove withdrawn records from the next build and check old detail and comparison links return the unavailable view. Already downloaded copies cannot be recalled.

### Independent source comparisons

The [offline editorial pilot](independent.md) compares tagged desktop and CLI source. Its private drafts require human review and a separate publication decision. The tool has no deployment or catalogue write path.

### Desktop masking self-test

Open `#release/desktop-1-0-1/desktop-1-0-2` for the [measured comparison](masking.md).
These two records use the original build PR #196. Only these records use the dedicated synthetic
reader test table. The other topics are unmeasured. Keep the two source commits in Site preflight
aligned with the catalogue and verify the [replay](check-masking.mjs) against both original ZIPs.
Require matching results from a second reproduction and editorial approval before deployment.
Never use a release name or user-supplied fragment as evidence of a test.

## Reader and developer paths

Open `#example` for Tiny App, `#limits` for what the report can establish, and `#install` for the two CLI paths and the standalone Desktop ZIP. The resources on the home page cover the issue workflow. The [follow-up draft](follow-up.md) stays outside the public asset set.

On 2026-12-14 the [video](https://youtu.be/PjG8Qn52Rk0) resolved to YouTube and its oEmbed title matched the demo. [Substack](https://gbor517420.substack.com/p/from-idea-to-reviewed-pull-request) and [X](https://x.com/GHeizer18469) returned the expected article and profile titles. The [Medium walkthrough](https://medium.com/@hga.posta/how-i-make-claude-code-show-what-it-checked-20e4121392dd) matched its title and author in the web reader. A direct scripted request received a 403 challenge. Recheck all four manually before promotion. The page loads no external embeds.

## Voluntary feedback

Respondents open `#respond` after their first attempt. Completion means producing a local HTML report. Usefulness means that report helped the respondent decide what to do next. An incomplete attempt skips the usefulness question. Changing either answer resets consent. Only opting in and following the draft link hands two fixed values to the mail app. The respondent decides whether to send. Email reveals sender information and can include a signature. The page has no submission endpoint, tracking ID or persistent survey state.

Manually extract one answer line per voluntary reply, excluding all mail metadata, and keep it outside the repository. Run `node site/tally.mjs` with the lines on standard input. For example, in a POSIX shell:

```sh
printf '%s\n' 'HGA1 first=yes useful=yes' 'HGA1 first=no useful=na' | node site/tally.mjs
```

This example gives 1/2 completed and 1/1 useful. Report counts alongside the rates. A zero denominator gives `null`. These are self-selected replies. There is no unique-user count or automatic deduplication. Retain only aggregates in project notes.

## Local checks

From the repository root, use Node 22 and Python 3.

```sh
node --test site/catalogue.test.mjs site/disclosure.test.mjs site/product.test.mjs
# With Chrome installed, pass the path to the Playwright Core 1.65.1 entry point.
node site/product.browser.mjs /path/to/node_modules/playwright-core/index.mjs
python3 -m http.server 8764 --directory site/public --bind 127.0.0.1
```

Open http://127.0.0.1:8764/ and use **Share a review** with `plugins/hga/skills/app-review/assets/example-report.json`. Check the preview and missing answers. Consent and copy the link. Open it in a fresh browser profile. Confirm the results match, editing controls are absent and no file contents appear in network requests. Try an invalid link ending in `#r/%` and check recovery. Repeat at a narrow viewport.

The demo uses the tiny-app smoke fixture, reviewed on 2026-12-12 with HGA 1.5.0. The optional answers are illustrative. No evidence is independently reproduced by this website.

## Public format and limits

The private HGA JSON schema and the public link format evolve independently. Both readers accept the original twelve check positions. The site emits v2 from a schema 1 report. No raw HTML, evidence, repository, commit, file path, command, summary or free-text note is projected. Treat the public app name, release version and build ID as public user input. Do not put secrets in them.

The URL fragment is `#r/` followed by URI-encoded JSON, limited to 2,400 characters including the prefix. Never reorder existing choices or check positions. Version changes are required for new semantics. See [the allowlist](public/disclosure.mjs) and [round-trip tests](disclosure.test.mjs).

| Format | JSON array in wire order |
| --- | --- |
| v1 (pilot) | `[1, name, version, reviewed, hga, results, statements]` |
| v2 | `[2, name, version, reviewed, hga, results, answers, platform, build, declared, run]` |

- **Source checks.** The date comes from the local review. The result string uses `+`, `-` and `?` for reported passes, reported failures and unknowns. Missing, unsupported, informational or excluded results stay unknown. A passing test run requires command evidence with zero exit status and no conflicting exit status. Source results never populate statements or measurements.
- **Developer statements.** V1 retains its five positional answers. V2 uses exactly the eleven keys in `fields`. Each integer identifies an answer, starting at 1. Zero means unknown. The developer can give a separate declaration date. Off-device purpose, categories, recipients and consent describe the whole app. Marketing data and recipients cover the marketing subset. Retention, export, stored data deletion, account deletion and uninstall are independent answers.
- **Runtime observations.** The developer can report one sample for the named release. It requires a platform, public build ID and measurement date. The site runs no app and does not attest that the source matches the build. Missing measurements use `run: null`. A supplied run has exactly `date`, `transfer`, `sessions`, `crashed` and `unresponsive`. Network activity uses an index into `transfers`, starting with unknown. A network-only observation leaves all three counts null. Each measured session count is an integer from zero through the session total (1 to 1,000,000,000). The same session can crash and freeze. A null count means unmeasured.
- **Uncertainty.** Unspecified platform uses zero. Missing build or declaration date uses null. Dates are calendar dates in YYYY-MM-DD format. A discrepancy warning keeps both inputs visible, including when a no-transfer claim conflicts with reported traffic. Warnings cover selected combinations only. Neither passing checks nor a quiet network sample establish the absence of data leaks.

Anyone can fabricate a link, copy it or change it. No identity, build or evidence is authenticated. The link cannot be withdrawn. Do not automatically publish from the local review skill. The [disabled publisher registry prototype](registry/README.md) in #168 has a separate Worker and configuration. It cannot revoke fragment links. The [searchable directory and release comparison](registry/README.md#release-directory) run in that separate prototype. Private previews and fragment links never enter the directory.

### Browser regression checks

Try a no-transfer statement alongside a reported marketing transfer. Supply a platform, build and date. Enter 50 sessions with zero crashes and leave freezes blank. Confirm that the preview shows the discrepancy, zero of 50 crashes and unknown freezes. Reject 51 of 50 crashes. Edit a preview and check that consent resets. Open an original v1 link after a v2 link. The pilot answers must return without stale measurements or warnings.

## Release workflow

Use one public static pilot during development. The [Site preflight workflow](../.github/workflows/site-preflight.yml) runs for PRs and main pushes that touch the site, its review fixtures or the workflow itself. Run it manually through GitHub Actions or reproduce it from the repository root with Node 22, npm and Bash.

```sh
bash site/preflight.sh
```

The check verifies the public file list, prints SHA-256 hashes, runs the test suites and dry-runs packaging for the pilot, registry, [private staging](registry/staging/README.md) and [invite-only dashboard](dashboard/README.md). It exercises the registry and dashboard bundles in disposable Miniflare storage. Use Node 22.19 or newer. Set `HGA_SITE_BROWSER=1` to include Chrome. Only synthetic data is used. No Cloudflare credentials, live requests or deployments are involved.

### Release the static pilot

1. Select the reviewed main commit in a clean checkout. Record its full SHA and the previous known-good pilot SHA. Verify the Site preflight result for that commit and complete the browser checks above. If you add a public file, review the allowlist in `check-pilot.mjs` as part of the change.
2. With the intended Cloudflare account and an approved release, deploy only the static Worker. The registry has a separate [maintainer review requirement](registry/README.md). Never substitute its config here.
3. Record the deployment version, run the read-only checks below after both deployments and repeat the browser checks on the live pilot. The commands compare all five served files and the global headers in `public/_headers` against the checkout. The script accepts only the fixed Worker, Pages and custom-domain targets. A mismatch before deployment is expected when the checkout differs from the live release.
4. To roll back, redeploy the last known-good static revision and verify it against its own asset files. Keep this verification script available for older revisions. Check link compatibility before rollback, since a v1 reader cannot open v2 links.

```sh
wrangler deploy --config site/wrangler.jsonc
node site/check-pilot.mjs --live
node site/check-pilot.mjs --pages
node site/check-pilot.mjs --domain
```

### Standalone download and custom domain

Before promoting the site, confirm that GitHub Releases offers the named Desktop ZIP and its
sidecar. Compare the SHA-256 with the value pinned on the installation page. Check the reviewed ZIP
locally with `node site/product.browser.mjs /path/to/playwright-core/index.mjs /path/to/HGA-App-Review-1.0.3.zip`.
The optional last argument tests a positive match. The default browser check tests mismatches, the
size limit, navigation and absence of external requests. The page reads at most 5 MB locally,
never extracts the ZIP and resets the selection on navigation. A matching hash cannot authenticate
a compromised site. Review the pinned value and version together when changing releases.

The [public site](https://hga.duumbi.dev/) uses the `hga-app-reviews` Pages project.
Azure DNS remains authoritative for `duumbi.dev`. The `hga` CNAME targets
`hga-app-reviews.pages.dev` with a 300-second TTL. Keep the Worker online for existing
fragment links. The canonical link identifies the public root. Shared links stay on
the current origin and keep their fragments in the browser.

For each release, deploy the same reviewed static files to the Worker and the Pages
production branch. Disable Worker version URLs explicitly with `preview_urls: false`
in the deployment configuration. Repeat the live and domain checks below.

If rebuilding the [#202](https://github.com/hgahub/hga-plugins/issues/202) binding, follow
the [Pages custom subdomain procedure](https://developers.cloudflare.com/pages/configuration/custom-domains/#add-a-custom-subdomain).

1. With operator approval, deploy the **same reviewed** `site/public` directory to a static Pages
   project with no Functions, registry binding or private data. Check its assigned Pages hostname,
   file hashes and headers. Keep the application and staging Workers separate.
2. Associate the exact custom hostname in Pages first. Confirm the Azure zone still has no conflicting
   record, then review the infrastructure preview for one CNAME from `hga` to the actual assigned
   Pages hostname. Stop if anything else changes. Leave the zone nameservers and apex alone.
3. After the approved DNS change and certificate activation, run `node site/check-pilot.mjs --domain`.
   Confirm mobile and desktop behavior, opt-in reset and both v1 and v2 synthetic links on both hosts.
   Never send real review fragments to the terminal or logs. Keep the browser-only sharing policy.
4. For a content rollback restore the previous approved assets on both surfaces. If abandoning the
   domain, remove only the new CNAME and wait for its TTL before detaching the hostname in Pages.

### When to add hosted staging

The current [workers.dev address](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/) is public without a custom domain. Use public-safe examples only. Start a private hosted environment before the first integration that needs remote identity, persistent publication, withdrawal or recovery testing. Use a separate Worker name, storage namespace and credentials. Explicitly protect or disable public and preview URLs, and verify isolation before accepting synthetic writes. A local run cannot verify remote permissions, routing or recovery.
