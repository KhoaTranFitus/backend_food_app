# Decisions, recovery and outstanding risks

## Keep rules as the default

Rules produced the better combination of speed and accuracy in the [measured comparison](measurements.md). Local inference is an experiment behind an explicit flag. The selected prompt recommends a service and a check with supporting IDs. A closed catalog supplies the human-facing text and documentation paths. The assistant rejects unsupported choices, including real IDs pointing at irrelevant signals. It has no execution or rollback interface.

Agreement with a rule is a publication condition, not independent proof of correctness. The displayed result is intentionally constrained to the rule's decision. A rule blind spot cannot be fixed by the model under this policy. The raw model, fallback frequency and author-provided reference labels must be evaluated independently. The rules and fixtures share an author. Another operator should review edge cases and add previously unseen scenarios before any broader rollout.

## Keep incident analysis off the request path

No Flask route, API contract, model weights or mobile UI changes are needed. The CLI and fixtures are excluded by the existing Docker allowlists. No account or inference server is required by tests. Validate a small packet before inference, and never send customer messages, location data, authentication material or screenshots. A stale or failed scrape cannot establish a service outage.

## Open work before a wider release

1. Revoke and replace previously exposed credentials before any live integration. History in the original repositories must be reviewed separately by their owners.
2. The 3.6G scan recorded 419 HIGH and 17 CRITICAL package findings across five supporting images. Review fixed versions and compatibility individually. The later API-only scan does not close these findings.
3. The previous external chat trial stopped at the first 429 with four questions unsubmitted. The local triage model has a different purpose. No live ranking claim follows from this phase.
4. Run the timed user exercise with people who have not studied the answer key. Do not claim any operator time savings before that measurement.
5. Keep the sample data and model local. Confirm distribution rights before publishing any recording or team data. The package includes no private benchmark inputs from real incidents, model weights, vendor credentials, or hosted deployment.
