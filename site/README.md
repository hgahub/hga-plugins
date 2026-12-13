# HGA App Reviews

This pilot turns a local HGA schema 1 JSON report into a limited disclosure. The developer supplies a public name, version and optional statements. There is no upload endpoint, account, persistent store or public index. Only files under `public/` ship.

## Local checks

From the repository root, use Node 22 and Python 3.

```sh
node --test site/disclosure.test.mjs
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

The check verifies the public file list, prints SHA-256 hashes, runs both test suites, dry-runs packaging for the pilot, registry and [private staging](registry/staging/README.md) Workers and exercises both registry bundles in disposable Miniflare storage. It uses synthetic data and needs no Cloudflare credentials. A green check does not deploy anything. The public pilot and its live data are never contacted by this workflow.

### Release the static pilot

1. Select the reviewed main commit in a clean checkout. Record its full SHA and the previous known-good pilot SHA. Verify the Site preflight result for that commit and complete the browser checks above. If you add a public file, review the allowlist in `check-pilot.mjs` as part of the change.
2. With the intended Cloudflare account and an approved release, deploy only the static Worker. The registry has a separate [maintainer review requirement](registry/README.md). Never substitute its config here.
3. Record the deployment version, run the read-only check below and repeat the browser checks on the live pilot. The command compares all four served files and the global headers in `public/_headers` against the checkout. The endpoint is fixed in the script. A mismatch before deployment is expected when the checkout differs from the live release.
4. To roll back, redeploy the last known-good static revision and verify it against its own asset files. Keep this verification script available for older revisions. Check link compatibility before rollback, since a v1 reader cannot open v2 links.

```sh
wrangler deploy --config site/wrangler.jsonc
node site/check-pilot.mjs --live
```

### When to add hosted staging

The current [workers.dev address](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/) is public without a custom domain. Use public-safe examples only. Start a private hosted environment before the first integration that needs remote identity, persistent publication, withdrawal or recovery testing. Use a separate Worker name, storage namespace and credentials. Explicitly protect or disable public and preview URLs, and verify isolation before accepting synthetic writes. A local run cannot verify remote permissions, routing or recovery.
