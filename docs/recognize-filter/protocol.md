# Recognize trial 3 · filtering workload leads

Freeze this protocol, the [frame](screen.json), [observations](baseline.json)
and implementation before acquiring candidate contents. Freeze the complete
reference in a second commit before scoring. No tuning after scoring.

## Cohort

The two earlier cohorts are development data. Use the same explicit web
service latency task, approved latency card snapshot, path pool, 12-file cap,
256 KiB limit and three slots as [trial 2](../recognize-ranking/protocol.md).
The frame lists group, public repository, default-branch commit and outcome.
It includes small load-test projects from GitHub name/description searches
and a convenience stratum of Go HTTP projects with benchmark opportunities.
Select in frame order, taking three k6, three Locust, two JMeter and four
service families. These groups describe selection, not expected outcomes.
Require a nonempty pool and, for the service stratum, a nonempty A. Exclude
forks, mirrors, related editions, prior families, incomplete trees and reused
file objects. No claims of population prevalence.

Apply trial 2 label rules to every file, including misses. A plan must drive
repeatable HTTP requests, with a workload schedule, parallelism or repetition.
Exclude client helpers, readiness probes, passive configuration, local
microbenchmarks, a single journey and ambiguous invocations. Label empty
files negative with an empty range. Inspect static source only. One assessor
sees filenames, without independent adjudication. Never execute upstream code.

## Arms and timing

- A is the original path baseline. C is the merged #234 content ranking with
  baseline fallback. D is the opt-in filtered mode. Only a failed path check
  can introduce new suggestions. A passing check permits only filtering the
  original list. A retained path needs a reason. No new path means no-match.
- Measure micro precision, useful slots, false leads, misses, family gains and
  losses and abstentions. Keep zero denominators undefined. Record all paths.
- Preflight every digest and line range. Use the original local batches for
  A and C. D reads each required blob once per family, verifies its Git digest
  and checks returned ranges against those same bytes. Include library loads
  for C and D. No cross-batch content cache. After one warm-up per arm rotate
  the starting arm over 31 batches. Divide each median by 12. Exclude shared
  preflight, downloads, Git processes and human time. Report CLI costs separately.

## Decisions

Local success requires a lower median than C, plus the same quality gate as
trial 2 against C. Require 12 families with at least four positive and three
negative, at least one D no-match, both arms returning paths, precision up at
least 10 percentage points, fewer false leads, no lost positive family and
no increase in missed files. Independently retain the original #213 gate
against A, including two new families, no lost family, at least 10 points
higher precision, no additional false leads or misses and at most 1 ms extra
per family. Require both gates for GO. Missing evidence invalidates the run.
A timing pass applies only to the recorded machine and sample. No deployment.
