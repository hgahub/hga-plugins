# CMake and CTest evidence in App Review

The strict static scan reads tracked, non-vendored `CMakeLists.txt` and `.cmake` files.
It never configures the project, follows includes, discovers a build directory or runs tests.
Use the generic profile for the desktop examples. There is no new CLI profile.

| Evidence | Check | What the report can say |
| --- | --- | --- |
| Literal [find_package](https://cmake.org/cmake/help/latest/command/find_package.html) request | `architecture.dependency_manifest` | A package request is declared. Resolution, versions installed and linking remain unknown. |
| Literal [add_test](https://cmake.org/cmake/help/latest/command/add_test.html) in either supported signature | `functionality.tests_exist` | A test is declared in source. A simple option guard is reported as conditional. |
| [enable_testing](https://cmake.org/cmake/help/latest/command/enable_testing.html) or `include(CTest)` | Context for the test declaration | The project contains a testing directive. The CTest module can depend on BUILD_TESTING. A directive alone cannot establish that a test exists. |
| Configuration or `ctest -N` listing | Separate observation | Only describes a particular build tree. Neither establishes a passing suite. |
| Approved CTest run | `functionality.tests_pass` | Strict review needs a matching test receipt for this checkout, an exit status and consistent counts. Static declarations cannot fill this check. |

The scanner records file paths and line numbers. It does not expose CMake arguments as evidence.
The two presence checks do not extend the tracker, lockfile, inventory or runtime-version parsers.
Results from other supported ecosystems remain available.

## Limits

The [reader](../plugins/hga/skills/app-review/scripts/cmake_checks.py) recognizes command names
case-insensitively and skips line and bracket comments, quoted strings inside other commands and
bracket arguments. It tracks local literal branches and labels simple variable guards as conditional.
After a possible early return, later declarations in the same file remain unresolved, even after
the enclosing conditional ends. Declarations in alternative branches are evaluated separately.
It does not evaluate variables, presets, platform conditions, function calls, directory reachability
or whether declarations in different files are active together. A declaration in a module does not
prove the module was loaded. The test name and command must be simple literals. Computed identities,
unsupported guards around relevant calls, malformed blocks and unreadable inputs can leave the check
pending. Unrelated custom commands can hide additional dependencies or tests. Generated
`CTestTestfile.cmake`, `cmake_install.cmake` and paths under `CMakeFiles` are excluded from this reader.

Use only an explicitly approved test command in a trusted, disposable environment. Review the
actual tests first. They can launch applications. HGA never suggests running a discovered CMake
command automatically. For a direct `ctest` or `ctest.exe` invocation, including a full path or
a quoted executable path containing spaces, the receipt parser checks
the captured output tail for a single English summary. Ambiguous, empty, skipped or listing-only
results cannot establish a pass. Output is local evidence and cannot authenticate the test program.

## Calibration on the same fixtures

The [calibration table](review-calibration.md) contains 24 previously approved examples and
eight proposed desktop labels. The desktop group uses the generic profile. Two rows reuse
the same Qt source tree to measure distinct checks. These preliminary fixture counts do not
estimate real-world precision.

| Desktop cases | Baseline 07ba529 | With CMake recognition |
| --- | ---: | ---: |
| Alerts matching proposed labels | 3 | 3 |
| False alerts | 5 | 0 |
| Missed expected alerts | 0 | 0 |
| Pending decisions | 0 | 2 |
| Decision coverage | 8/8 | 6/8 |

The Qt dependency and test declarations and the conditional test moved from failed to OK.
Two computed names moved from failed to pending. A comment, an inactive test and a testing
directive without registration still trigger the expected alerts. The 24 original results,
labels and input digests are unchanged.

Run from the root with the baseline commit available locally. Use Git Bash or a Unix shell.

```bash
set -eo pipefail
tmp=$(mktemp -d)
git archive 07ba5294f27be0ca5d5bff0d2e1d380057144e6d plugins/hga/skills/app-review scripts docs/review-approvals.json smoke-test/fixtures/tiny-app | tar -xf - -C "$tmp"
cp scripts/review_calibration.py "$tmp/scripts/"
python3 "$tmp/scripts/review_calibration.py" > "$tmp/before.md"
python3 scripts/review_calibration.py > "$tmp/after.md"
cmp "$tmp/after.md" docs/review-calibration.md
grep '^| desktop' "$tmp/before.md" "$tmp/after.md"
```

## Configuration control

On macOS with CMake 3.31.6, a separate synthetic project used `project(DeclarationControl NONE)`,
`enable_testing()` and `add_test(NAME unit COMMAND cmake -E true)` inside `if(BUILD_TESTING)`.
The strict scan found a conditional declaration. In separate build directories, `ctest -N`
listed zero tests with the option OFF and one with it ON. Only the subsequent explicit run
in the ON build produced one pass and zero failures. This control uses no application code.
