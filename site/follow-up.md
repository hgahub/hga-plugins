# Draft · A green build and a broken handoff

For editorial review only. No publication is scheduled.

A developer sends a pull request for part of an issue. The description says `Ref #17` so the rest of the work stays open. HGA accepts the link when the author hands off the PR. A teammate checks the same PR in another session and gets a warning to fix the link. What changed?

The two commands disagreed about what a valid reference looked like. In [PR #192](https://github.com/hgahub/hga-plugins/pull/192), the handoff step already supported partial work. The new verifier always applied the usual closing rule. [Six CI jobs passed](https://github.com/hgahub/hga-plugins/actions/runs/49266641850) before [the review caught the regression](https://github.com/hgahub/hga-plugins/pull/192#discussion_r4911738729).

## Same sample, different result

We reproduced the bug with a simulated PR. The first requirement was met and the second, C2, was deferred. The PR referenced the correct issue and closed nothing.

| Version | What the verifier reported |
| --- | --- |
| [Before](https://github.com/hgahub/hga-plugins/blob/97cccf1a8d39cafe876be32ae2d691e82779b4e8/plugins/hga/skills/issue/scripts/hga_issue.py#L4199) | The issue link and C2 were unresolved. Trying to select partial work with `--partial` produced a command-line error. |
| [After](https://github.com/hgahub/hga-plugins/commit/181612e1607d02551c68b804ca71300191578917) | With `--partial`, the link passed. Only C2 remained unresolved, including after resuming the handover. |

The useful outcome here is an accurate reason to stop. Changing a correct reference to close the issue would risk hiding unfinished work. The verifier still exits with a nonzero status until C2 is addressed.

The [regression tests](https://github.com/hgahub/hga-plugins/blob/181612e1607d02551c68b804ca71300191578917/tests/py/test_issue_verify.py#L137) also reject the wrong issue number and a partial PR that closes the issue. Run `python -m pytest tests/py/test_issue_verify.py -k partial` at the fixed commit to reproduce the three cases. [All six jobs passed again](https://github.com/hgahub/hga-plugins/actions/runs/49269653974).

When reading an app review, try the same question. Which case did the passing test actually exercise? In the Tiny App example, a successful test run and a reported error-handling gap can both be true.
