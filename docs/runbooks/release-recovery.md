# API outage and release recovery

## Triage

1. Check `up{job="foodapp"}` and the Prometheus targets page. The down alert needs two failed 5-second observations or a missing target. Check `http://127.0.0.1:15530/health/ready` separately. A failed exporter with a healthy API needs monitoring repair.
2. Verify the Compose project, local port binding, image ID and demo mode. Keep the Phase 3 lab, the separate rehearsal and the stable Phase 2 release distinct. Pause if another operator is switching or a pending manifest exists.
3. Compare A and B using the same healthy fixture. A candidate with failed readiness is blocked before a switch. For a dependency incident affecting both versions, follow [missing directions](tomtom-partial.md).

## Restore

- For the isolated lab, `./scripts/observe.ps1 -Action Start -Profile Full` rebuilds the demo and starts the monitoring stack. Use `./scripts/incident.ps1 -Scenario Recover` once ready. A restart invalidates in-memory sessions. Select the sample account again. The fixture has no persistent chat history.
- To rehearse the release procedure only, use the verified Phase 3 work directory and `./scripts/phase3.ps1 -Entry rehearse.py`. This requires the recorded local A image, the latest successful verification manifest and empty ports 15532–15533. The script checks a blocked release, a bad result after switching, automatic recovery, a good release and manual rollback. The stable service stays on 15500.
- For a real local Phase 2 switch, only the release owner may initiate rollback. Check the target, previous image digest and the current manifest using [Phase 2](../PHASE-2.md). Use the matching previous release only when the failure reproduces on B alone. Never delete a pending record to force the next switch. Investigate the active image and preserve evidence first.

## Confirm

Check live and ready, login, search by name, both favorites lists and both ordered routes. Confirm a healthy scrape, alert clearance and fresh data. Report time to readiness, first usable plan and first clear separately. Clean-room startup in S6 uses a cached image on 15531 with a fresh fixture. It does not restore Firebase, real identities, conversations or remote infrastructure.
