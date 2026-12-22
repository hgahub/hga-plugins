# Independent source comparisons · pilot 206

**Publication status at intake — HOLD.** This pilot prepares private reading copies for an editor.
Merging the tool cannot add a release to the catalogue. The owner makes a separate decision
for each comparison. The draft, editorial text and review record stay outside this repository.

## Scope of the evidence

The question for a reader is whether a change between two tags matters for their setup.
We compare selected public source files. The artifact boundary is an annotated Git tag object
and its peeled commit. [The pins and line selections](independent.py) fix both identities
and the reviewed paths. Source selection dates are per pair. The qBittorrent references
were extended on 22 December 2026. The Prettier selection dates from 16 December 2026.
A later source selection needs a new review date and fresh decisions.

| Comparison | Reading scope | Outside this sample |
| --- | --- | --- |
| qBittorrent [5.3.0](https://github.com/qbittorrent/qBittorrent/tree/release-5.3.0) → [5.3.1](https://github.com/qbittorrent/qBittorrent/tree/release-5.3.1) | CMake GUI, WEBUI and TESTING options, GUI and headless preference fallbacks, desktop search state, Windows/macOS updater, Windows NSIS cleanup sections | Downstream build flags, active listeners, peer traffic, actual requests, installed files, other uninstallers |
| Prettier [3.5.3](https://github.com/prettier/prettier/tree/3.5.3) → [3.6.0](https://github.com/prettier/prettier/tree/3.6.0) | Node engine requirement, build script, CLI entry, flag and environment selection, regular formatter cache | Built npm tarballs, experimental implementation internals, plugins, package manager lifecycle and removal |

The second pair isolates a [documented CLI transition](https://prettier.io/blog/2025/06/23/3.6.0)
in a different ecosystem. It is a historical control. Neither pair represents every
release or a recommendation about which version to install.

Only read these public files for source commentary. Consult the upstream
[qBittorrent COPYING](https://github.com/qbittorrent/qBittorrent/blob/f3cfbccd42dc07e7aa174b525f6d6dfd2d0595a0/COPYING)
and [Prettier LICENSE](https://github.com/prettier/prettier/blob/e1c8095fd070ba621b89a63f938f783e131eb845/LICENSE).
Use original summaries and public permalinks. Do not copy upstream files, contact running services,
collect user data, install dependencies, configure builds, execute project code or probe networks.
Do not present the work as a publisher submission, endorsement or full HGA app audit.

HGA checks for a dependency declaration on the selected files only. The qBittorrent check also
requires unresolved dynamic CTest registration in the cited test file. The Node check verifies
the tagged manifest name, version and launcher. Neither establishes that the program or its tests
ran. A human must still trace the cited lines, including conditions, callers and platform guards.
A compiled option, preference fallback and observed first run answer three different questions.
Keep actual transfers, marketing use, retention duration and uninstall outcome unknown.
Cache cleanup during a run cannot establish what an uninstaller does. A later runtime study needs
separate permission, an installer or package digest, platform, configuration and a disposable profile.

## Prepare one pair for a decision

Use a private directory outside repositories and sync folders. For a qBittorrent-only
review, run the following from the HGA root. Fill in the two sets of notes before
rendering. Only the two selected bare repositories are needed.

```bash
set -eu
umask 077
work=$(mktemp -d)
for tag in release-5.3.0 release-5.3.1; do
  git clone --bare --depth 1 --single-branch --branch "$tag" https://github.com/qbittorrent/qBittorrent.git "$work/$tag.git"
done
python3 -I site/independent.py --app qBittorrent --template > "$work/notes.json"
```

After editing the notes, generate the private reading copy.

```bash
python3 -I site/independent.py --app qBittorrent --sources "$work" --notes "$work/notes.json" --output "$work/qbt.html"
```

Use `--app Prettier` with its two tags for the other pair. Each mode rejects unrelated or
missing commits. Record the printed digest for each individual file. Changes to reference
ranges or layout produce a new digest, so keep earlier drafts with their original HGA revision.
An earlier decision does not transfer to a regenerated file with different bytes.

## Reproduce the combined private draft

Use Python 3.9+, Git and a trusted HGA checkout. Use a fresh private directory **outside** all
repositories and sync folders. Fetch just the four public tags. No working tree is created.
Only the clone commands need network access. Do not substitute someone else's Git directory
or configuration. Pinning detects a moved tag but does not authenticate a publisher signature.

```bash
set -eu
umask 077
work=$(mktemp -d)
for tag in release-5.3.0 release-5.3.1; do
  git clone --bare --depth 1 --single-branch --branch "$tag" https://github.com/qbittorrent/qBittorrent.git "$work/$tag.git"
done
for tag in 3.5.3 3.6.0; do
  git clone --bare --depth 1 --single-branch --branch "$tag" https://github.com/prettier/prettier.git "$work/$tag.git"
done
python3 -I site/independent.py --template > "$work/editorial.json"
```

Fill each commit's fields locally from the cited paths. To reproduce an existing draft exactly,
use the same private editorial JSON, HGA revision and stylesheet. Each value accepts one short
plain-text interpretation (up to 400 characters). Use explicit uncertainty where evidence ends.
Never include identifiers, personal data, secret values, raw logs or private paths. The shape and
HTML checks cannot detect a private fact in otherwise valid prose.

```bash
python3 -I site/independent.py --sources "$work" --notes "$work/editorial.json" --output "$work/comparison.html"
python3 -m pytest -q tests/py/test_independent.py
node site/check-pilot.mjs
```

The renderer reads Git objects directly, checks every line range and prints the SHA-256 of
the exact HTML bytes. It refuses to overwrite a file. The preview has no scripts or external
assets. Opening an evidence link contacts the linked site. The correction link opens a mail
draft. Sending it reveals the sender's address. Keep the private copy and digest together.
Never put the HTML or raw inputs under `site/public/`. Site preflight checks the asset allowlist.

## Human review and decision record

1. A human editor checks **each pair** against its pinned files, checks the difference in context,
   verifies attribution and removes sensitive details. For Windows components check the
   [NSIS section semantics](https://nsis.sourceforge.io/Docs/Chapter4.html#sections).
2. Before showing the source links, ask a reader what changed, which setting could affect their
   own setup, and what remains unknown. Then ask them to locate supporting lines and the correction
   contact. Record anonymized counts of correct answers and misunderstandings, including the
   number of readers. No reader trial means usefulness is unmeasured.
3. Record the following privately for each pair. A missing decision, unresolved objection,
   changed hash or changed source keeps the pair on hold. Human review alone cannot authorize release.

| Field | Required record |
| --- | --- |
| Scope | Pair, both full commits, HGA revision, draft SHA-256 and date |
| Human editor | Review date, evidence checks, redactions and accept / revise |
| Owner | Separate dated hold / decline / approve decision for this exact pair and digest |
| Corrections | Public release IDs, contact check, correction or withdrawal history |

4. Only after both approvals prepare a separate publication PR using the reviewed public facts.
   The current catalogue has no fields for these source-specific differences. Preserve their meaning
   in a reviewed schema change before publishing. Do not substitute publisher answers, simulated
   entries or a zero-valued runtime sample. Verify the public rendering against the approved text.
   Deployment requires its own operator decision.
5. The existing **Suggest a correction** route accepts a public version, claim and evidence link.
   Recheck challenged claims, withhold disputed entries, and link corrections to the prior decision.
   Rebuild after withdrawal and test the old detail and comparison routes. Downloaded copies cannot
   be recalled.
