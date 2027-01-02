# Missing or inconsistent signals

Confirm the job and look at target health, last scrape and the same version of the readiness probe. The two supported Prometheus profiles use loopback ports 19090 (foodapp) and 19096 (foodapp36). Scrape intervals are five seconds. The down alert can also fire for an absent target.

- If up is zero while the API is ready, inspect the scrape path and target discovery before treating it as a product outage.
- If there is only an HTTP 5xx count, gather the latest readiness, route status and dependency outcomes from one window. A missing series is unknown.
- For conflicting evidence, check clocks, version and worker restarts. A rolling window is process-local. Counter increases are estimates and do not identify individual calls.
- Do not roll back without evidence tying a change to a failure. See the [release runbook](../runbooks/release-recovery.md).
