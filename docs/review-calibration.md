# Application profile calibration

Reproduce with `python3 scripts/review_calibration.py`. Each synthetic case labels one script check. These counts describe the fixtures only. They do not estimate accuracy on real applications.

Owner-approved examples: **24** (minimum 15 before any accuracy claim). Record explicit decisions in `docs/review-approvals.json`, keyed by case ID, with `sha256` from the table and `source` linking the owner's decision. Changed inputs or labels invalidate approval.

Precision counts correct alerts among failures. Decision coverage counts passes and failures among all labels, including pending and excluded cases in the denominator. Misses are positive labels marked OK. Pending positives are shown separately. This differs from dimension coverage in application reports.

Explicit application profiles exclude absent coding-agent instructions. Tracked but unusable instructions still fail. CLI dependency manifests and benchmarks, library runtime pins, and mobile runtime pins and benchmarks need additional context when absent. Missing web-service benchmarks remain alerts. The generic default keeps the original presence checks.

Desktop is a fixture group using the generic profile. Its proposed labels concern source declarations only. A conditional declaration counts as present. Computed names require further assessment. See the [before/after comparison](cmake-review.md) for the baseline and limits.

| Profile | Precision | Decision coverage | False alerts | Misses | Pending (positive) | Excluded |
|---|---|---|---|---|---|---|
| cli | 1/1 (100%) | 2/6 (33%) | 0 | 0 | 3 (0) | 1 |
| library | 2/3 (67%) | 5/6 (83%) | 1 | 0 | 1 (0) | 0 |
| web-service | 4/4 (100%) | 6/6 (100%) | 0 | 0 | 0 (0) | 0 |
| mobile | 2/2 (100%) | 4/6 (67%) | 0 | 0 | 2 (1) | 0 |
| desktop | 3/3 (100%) | 6/8 (75%) | 0 | 0 | 2 (0) | 0 |

The masking test deliberately keeps a realistic token visible to the scanner. A filename alone cannot establish that a token is synthetic. The mobile startup target is known to the labeller but cannot be inferred from the file list.

| Case | Check | Scenario | Alert expected | Observed | Approved | Input SHA-256 |
|---|---|---|---|---|---|---|
| cli-1 | security.credential_patterns | Hardcoded token in settings | yes | failed | yes | `75a9eb3d0afbbbf60932e192ef1653dcefe658e13fbf53c87df0de3d0ee6355f` |
| cli-2 | security.credential_patterns | Generated lock identifier | no | ok | yes | `a1b268252f4bcf0e182fecee889605f757a0b9b60e8acdca0b949dcd26facdb3` |
| cli-3 | security.credential_patterns | Quoted parser input | no | not_assessed | yes | `b34a8f1c1e63f2c2a1769fd1fa5fa9af0b23359fd98060104598af8f2d721790` |
| cli-4 | architecture.dependency_manifest | Standard library only | no | not_assessed | yes | `b1f9f0b00e2d62e450516b7a939405955565df24f1b59454c1f752b1bc5158de` |
| cli-5 | performance.benchmarks_exist | Local to-do list without a performance target | no | not_assessed | yes | `e4fe0071b7b63751128f49ea9477c7de6b027ecd852b949c32df0008c197c09d` |
| cli-6 | support.agent_instructions | No coding agent used | no | excluded | yes | `e96dc5283ca219848c42ac3a089b5c0665f1707d8bf45d125e6069905fb4437c` |
| library-1 | security.credential_patterns | Password assigned in integration test | yes | failed | yes | `11e860ed0388230a84d4e3ece6992690f15d18516bbd9fffbe8e7eda0179b190` |
| library-2 | security.credential_patterns | Synthetic token in masking test | no | failed | yes | `92c9a6c4d6e48c0b2a42a013a08d5f3cb1782c99233bd0715ace0b040592a9a6` |
| library-3 | security.credential_patterns | Generated request identifier | no | ok | yes | `d8edb62495b08d2813162e77a80a5fbb631b06350e11bad2a7020bb82d83d3e9` |
| library-4 | reliability.runtime_pinned | Consumer selects runtime | no | not_assessed | yes | `29b538a6d13ae9809c2d668eaa0d2cbb851421061a71bdc68575c34ff0e9ca20` |
| library-5 | support.agent_instructions | Empty instructions file | yes | failed | yes | `088152f4d0e0baf4bd60c2424901bc2e479455b45d736474cc8d917e1d6a316b` |
| library-6 | hidden_functions.tracking_sdk | No analytics dependency | no | ok | yes | `a0baded44c36192b0f0cbf9d1d1d152de1cb02674ef0303c63160f58c60ffc8f` |
| web-service-1 | security.credential_patterns | Server credential | yes | failed | yes | `e2efa129ef4b01f09812e35db2d0030e57bf7982d06610cae2c8f7ffabb794c1` |
| web-service-2 | security.credential_patterns | Ordinary request identifier | no | ok | yes | `076da332456968020107912f34d3b3019c2a1d7a20cb5e407372be77609a8b9a` |
| web-service-3 | hidden_functions.tracking_sdk | Analytics dependency | yes | failed | yes | `f248f9022e7ed436b299aed549a8cc50f7244a4420faadadf46716f7412e1254` |
| web-service-4 | performance.benchmarks_exist | No load benchmark for latency target | yes | failed | yes | `f39d1fc82d35bbe78abaa477d1c5821eacf74a493c8a95b551d19d54f9c11997` |
| web-service-5 | performance.benchmarks_exist | Load benchmark present | no | ok | yes | `b8a62fd16849bc658bcee3be10091e1c2ff5523b5acf4a47637cbfa0caab594e` |
| web-service-6 | reliability.runtime_pinned | Deployment runtime unspecified | yes | failed | yes | `216b7eedc46dddbeac4306a304b5f0184f1522e166f2c7f4db7c5dde89d6a94e` |
| mobile-1 | security.credential_patterns | Hardcoded app credential | yes | failed | yes | `6cc64e60ffb71c04e145c0656cb034479fd472ba66fc5e521e26feb7fc4211f1` |
| mobile-2 | security.credential_patterns | Ordinary build identifier | no | ok | yes | `02ac8e20407e6149eda03e45b043fcdf5307c7bfdd8f4629cd00e51812f28ee2` |
| mobile-3 | hidden_functions.tracking_sdk | Android analytics SDK | yes | failed | yes | `7ccd23a6dfd680078a9950580b76dba980f16ed85913e1358e5578b36ba95e73` |
| mobile-4 | hidden_functions.tracking_sdk | No analytics SDK | no | ok | yes | `be73fccc4fa0c5e45a98f9217cb0720b77e8e39d5f01023961a7a66e49202742` |
| mobile-5 | reliability.runtime_pinned | Platform SDK in Gradle | no | not_assessed | yes | `eaaa29a30306c07dbe18bf74671526f7406a46f2b4f44ae545f45130c92ac3df` |
| mobile-6 | performance.benchmarks_exist | Missing startup benchmark for launch target | yes | not_assessed | yes | `fc5377b0de0ed7d19fe03a6a0f7481d06aabf18faf1e0d6c32550060ccb1625f` |
| desktop-1 | architecture.dependency_manifest | Qt Widgets package request | no | ok | no | `5a9c01d94e7f7bfb4c0882345de417efbce74261c7b2a566a06f3edb3708ae1e` |
| desktop-2 | functionality.tests_exist | Qt offscreen test declaration | no | ok | no | `01c69d1f2dd5b124b4322f6b56db854d1f48bcb12a1175f50557f2d6ab718b70` |
| desktop-3 | functionality.tests_exist | Test behind a build option | no | ok | no | `28a3a6c4a84826a27d0d6e0a1bb75dcda069f4025f21a11d0852c79739ad7a4a` |
| desktop-4 | architecture.dependency_manifest | Commented package request | yes | failed | no | `8e1ed9274af7e73c226ab81914c1709016d980219b973bddd12577d1bbac1423` |
| desktop-5 | functionality.tests_exist | Disabled registration | yes | failed | no | `aee7c4d61b89d4420e8ac4f0f32978aeb18b71ab2842b537435227d055ea9612` |
| desktop-6 | functionality.tests_exist | Testing enabled without a test | yes | failed | no | `38643a2888371e1f5a40fb41cc11c35297ca338dc37eb5b3a2e4c2e61df725b4` |
| desktop-7 | architecture.dependency_manifest | Computed package name | no | not_assessed | no | `4e14c9e6dffc4ec59ce580e21b7ca2cc78a6374588283a806cbc4a5e1d596153` |
| desktop-8 | functionality.tests_exist | Computed test name | no | not_assessed | no | `2cae88a356bf896a4a86988f808b5358e749c086d656330bdc397584d8bd0f84` |
