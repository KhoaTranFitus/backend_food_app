# Missing directions while route planning returns HTTP 200

## Identify the impact

A plan can still have three correctly ordered stops while the directions provider supplies only one valid leg. The app should hide the entire line, retain the markers and offer a retry. Distance is an estimate. Treat a visible shortcut or stale directions as a correctness incident.

1. Open the local [dashboard](http://127.0.0.1:13000/d/foodapp-ops) and [alerts](http://127.0.0.1:19090/alerts). Check the time range and target first. A missing series cannot prove recovery.
2. Check `up{job="foodapp"}` and `foodapp_route_degradation_threshold_met`. Three incomplete plans in the last 30 seconds trigger the route alert. The window is in one worker and resets on restart.
3. Compare the route ratio with HTTP 5xx. Check `sum by (outcome) (increase(foodapp_dependency_requests_total{provider="tomtom"}[2m]))`. Use the counter for trends. The gauge and redacted events establish the exact threshold.
4. From the backend directory, use `./scripts/trace.ps1 -RequestId <32-hex-id>` with the support code on the affected plan. Match endpoint, outcome, duration, missing count and request ID. Avoid logging headers, queries, GPS or user content. Logs rotate and may be gone after a restart.

## Respond

- For timeouts or rate limits across both versions, keep the ordered list available. Do not encourage repeated retries or roll back on an alert alone.
- A malformed payload or missing leg after a release merits a matched A/B replay. If only B fails under healthy dependencies, use [release recovery](release-recovery.md).
- For an intentional local drill only, run `./scripts/incident.ps1 -Scenario Recover`. It resets the isolated fixture and requests a fresh complete route. It has no effect on external providers.

## Verify

Check readiness, fresh plans for both sample users, zero missing segments, three markers and five sample points. Check that the line returns, the warning clears, the target stays up and the alert clears after the window plus scrape and evaluation delay. A quiet period alone is insufficient. Record the onset, first alert, restoration, first complete response and first clear separately. If the target is down, follow the recovery runbook.
