# Three-minute walkthrough

The demo works from the backend directory without a server. Use an approved synthetic capture of the original map if available. Otherwise show the contract fixture for the route. Keep private device data and pairing codes out of the presentation.

| Elapsed | What to show | What to say |
|---|---|---|
| 0–30 s | [Complete plan](../../contracts/v2/route.json) and [incomplete plan](../../contracts/v2/partial.json) | Three stops can still be correct while the road geometry is missing. A shortcut line would mislead the user. |
| 30–90 s | [Synthetic provider drill](incident.md) and [evidence](evidence/live2-drill.json) | Each of three requests returned HTTP 200 and one missing segment. The application kept the stops and hid the line. The alert fired four seconds after the third failed plan. |
| 90–135 s | First CLI command below and [routing runbook](routing.md) | The collector saw an incomplete route but had no proof of a TomTom timeout. Check the route evidence first. The Prometheus estimate is not the exact event count. |
| 135–180 s | [After snapshot](evidence/after-packet.json) and [measurements](measurements.md) | A new complete plan succeeded before the alert cleared. We kept rules as the default after testing a local model. Eleven of its twelve responses failed the strict publication check. |

~~~powershell
python -m tools.incident_assistant --input docs/operations/evidence/during-packet.json
python -m tools.incident_assistant --input docs/operations/evidence/after-packet.json
~~~

The second command should abstain because the post-recovery packet lacks the earlier incident. Verify recovery separately against the timeline. For a supplementary provider-specific example, use `tools/incident_assistant/examples/tomtom-partial.json` and explicitly identify it as a different synthetic case. Discuss rollback using the [existing release runbook](../runbooks/release-recovery.md). Do not run a rollback as part of this talk.
