# Item-level results for the frozen synthetic suite

Open this file after the timed exercise. IDs refer to the observations within one case. A dash means no evidence ID. Unsupported means the model output failed the evidence or decision check. Times exclude loading the model and starting Python.

| ID | Target | Expected check | Rule check | Model group | Model check | Raw IDs | Final group | Final check | Shown IDs | Fallback | Rules ms | Local path ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| K001 | chat | chat_quota | chat_quota | chat | chat_latency | E2 | chat | chat_quota | E1 | unsupported | 0.5602 | 4558.14 |
| K002 | contract | compare_contract | compare_contract | contract | compare_contract | E1+E2 | contract | compare_contract | E1 | unsupported | 0.4848 | 2755.14 |
| K003 | recovered | verify_recovery | verify_recovery | tomtom | map_latency | E1+E2 | recovered | verify_recovery | E1+E2+E3+E4 | unsupported | 0.9527 | 2557.33 |
| K004 | firebase | auth_health | auth_health | firebase | auth_health | E1+E3+E4 | firebase | auth_health | E1 | unsupported | 0.7122 | 3193.73 |
| K005 | chat | chat_latency | chat_latency | tomtom | map_latency | E1 | chat | chat_latency | E2 | unsupported | 0.4915 | 2204.36 |
| K006 | osrm | roads_health | roads_health | routing | route_trace | E3+E4+E5 | osrm | roads_health | E2+E3 | unsupported | 0.6202 | 3186.76 |
| K007 | credentials | auth_header | auth_header | firebase | auth_health | E1+E2+E3+E4 | credentials | auth_header | E1+E2 | unsupported | 0.5259 | 3366.6 |
| K008 | unknown | gather | gather | tomtom | map_latency | E1 | unknown | gather | - | unsupported | 0.3441 | 2053.22 |
| K009 | tomtom | map_latency | map_latency | tomtom | map_latency | E1+E5 | tomtom | map_latency | E1+E5 | none | 0.4969 | 2839.11 |
| K010 | release | compare_ready | compare_ready | tomtom | map_latency | E1 | release | compare_ready | E2+E3 | unsupported | 0.3342 | 2288.45 |
| K011 | unknown | gather | gather | tomtom | map_latency | E1+E2 | unknown | gather | - | unsupported | 0.3102 | 2351.26 |
| K012 | monitoring | scrape | scrape | tomtom | map_latency | E1+E2 | monitoring | scrape | E1+E2 | unsupported | 0.3505 | 2382.97 |
