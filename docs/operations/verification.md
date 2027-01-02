# Verification record · 29 December 2026

The baseline was backend `19b5050` and mobile `abf2d3e` on `codex/foodapp-reliability`. The following checks were run locally on the working copies. No remote workflow was dispatched.

| Check | Observed result | Limits |
|---|---|---|
| Backend | 239 pytest passed, including 75 incident tests. Ruff passed the CI selection and the stricter checks on the new modules. | Offline clients and isolated fixtures. |
| Mobile | 73 Jest tests in seven suites, ESLint passed. | Only README changed. No new iOS bundle, physical-device session or tunnel in this phase. |
| Contracts | All 8 v1 and 10 v2 JSON files matched across repositories. | Includes example cases and schemas. |
| API smoke | Demo and identity checks passed. | Firebase SDK boundary mocked. |
| Workflow | actionlint passed for both workflows. Existing pytest discovers the new suite. | No workflow or runner permission changes. |
| Reproduction | Fresh directory, new virtual environment, local copies of jsonschema 4.25.1 and dependencies. Six examples, three live snapshots and unavailable-model fallback verified. | No network installation or machine-specific secrets needed. |
| Benchmark | Original three sets of predictions rescored. Fresh rules run matched. | Full [evaluation limits](evaluation.md) apply. |
| Live drill | API files verified, three degraded HTTP 200 responses, firing alert, complete plan and cleared alert observed. | Cached base image and read-only source mounts. See [timeline](incident.md). |
| Container | API image prefix `5483c9aa35f2`, UID 10001. Trivy 0.77.0 used the local vulnerability database dated 28 December. No HIGH or CRITICAL findings for that image. | No claim about the mounted code, current database, other images or production safety. |
| Distribution | Gitleaks scanned source snapshots and the review artifacts with redaction. No leak was found in the checked copies after clarifying two checksum labels. | This check does not remove historical keys. |
| User exercise | A browser automation test completed all 12 screens and checked the two arms, six pairs and JSON download. | No participant timings or productivity claim. |

## Boundaries

The default demo uses no external model or billable services. The original application remains separate. The volunteer exercise and the review of previous supporting-image findings remain open. Changes are local. Do not publish the package without team review.
