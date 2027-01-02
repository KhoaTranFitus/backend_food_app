# Local routing or recovery

1. Confirm the job, version and time range. Use the local OSRM dashboard for foodapp36. The Phase 3 TomTom fixture uses foodapp and has its own [runbook](../runbooks/tomtom-partial.md).
2. Compare the route status with the number of missing legs and the API readiness probe. A successful HTTP response alone cannot prove usable directions. Exclude unsupported areas and coincident points. Check for three qualifying failures within 30 seconds in the same worker.
3. If OSRM is explicitly unavailable, check the roads service state and network path from the API. Do not send user coordinates. A partial route without provider evidence calls for a trace, not a provider attribution.
4. Verify a fresh complete plan and a cleared alert. A timestamp older than the observation window cannot establish a current outage. An alert may outlast the underlying incident.

Record the first failed plan, alert time, first verified complete plan and alert clear time separately. If container readiness also fails, use [release recovery](../runbooks/release-recovery.md). Never switch a release on this tool's advice alone.
