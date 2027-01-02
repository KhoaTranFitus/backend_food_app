# Incident review · Incomplete directions with HTTP 200

On 29 December 2026 a synthetic routing provider in an isolated Compose project returned an empty segment. The API kept three stops in order, returned HTTP 200 and withheld the entire path. The user still had a useful plan but could not follow a road line. The absence of a 5xx spike would have missed this problem.

## What happened

| Event | Observation |
|---|---|
| Before injection | Healthy login and full three-stop plan. Prometheus reported the API up. |
| Injected partial failure | Three sequential requests each lost one leg. All three returned 200 with zero route coordinates. |
| 4.00 s after the third incomplete response | Observed FoodAppRouteDegraded firing on the Phase 3 job. The API remained up. |
| During the incident | [Snapshot](evidence/during-packet.json) and [report](evidence/during-result.json) selected route_trace. E3 was a rounded counter increase of 4. The three actual responses are in the [timeline](evidence/live2-drill.json). |
| 0.022 s after the fixture reset returned | The existing demo session yielded a complete plan. This is a single local probe, not a production recovery objective. |
| 29.62 s after the same reset | The route gauge was zero, the alert had cleared and up was still one. A subsequent complete plan succeeded. |

The direct control action was a simulated empty result. No external directions request was made. The filtered metrics did not demonstrate a timeout. The assistant therefore asked to trace the route instead of selecting a provider-specific remedy. A standalone [after snapshot](evidence/after-packet.json) had no history of the prior fault and returned insufficient evidence. The drill independently verified recovery. See [before](evidence/before-packet.json) for comparison.

## Recovery and limits

The first launch revealed an older cached API image missing demo/main.py. We stopped that attempt before injecting a fault. A second isolated deployment mounted ten allowlisted files read-only and compared their digests with the working tree. The provider and lab entry points used existing read-only mounts. The API ran as UID 10001. The test restored the fixture and removed only its own project resources. No production change or release rollback took place.

Keep exact response counts and Prometheus estimates separate. To distinguish a timeout from an empty result, inspect the outcome metric in the [routing guide](routing.md). Use [release recovery](../runbooks/release-recovery.md) only when version-specific evidence warrants it. The current CLI cannot correlate a new incident with earlier snapshots automatically.

### Replay the older OSRM drill

The [OSRM replay](../../tools/incident_assistant/examples/osrm-degraded.json) maps the 28 December roads-offline event, three degraded HTTP responses and subsequent alert to E1–E4. The [API replay](../../tools/incident_assistant/examples/api-offline.json) maps the independent API stop, target-down scrape and alert to E1–E3. Both use relative time and safe numeric fields from the local 3.6G timeline. That older OSRM drill measured 8.59 s to alert after the third failure and 2.17 s to a complete route after service start. The different providers and reset procedures preclude a performance comparison.
