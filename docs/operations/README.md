# Operating FoodApp in the local lab

The first decision is what to check next. A rule result can point to a service, flag an ambiguous incident or suggest verifying a recovery. The tool cannot execute shell commands, change a deployment or send a remediation request.

[Measurements](measurements.md) · [Incident review](incident.md) · [Demo](demo.md) · [Design and risks](decisions.md) · [Bench protocol](evaluation.md) · [Verification record](verification.md)

## Quick start

From the backend root, use the Python environment described in the [project README](../../README.md). The CLI only requires Python and jsonschema. Run these commands with the same interpreter.

~~~powershell
python -m tools.incident_assistant --input tools/incident_assistant/examples/tomtom-partial.json
python -m tools.incident_assistant --input tools/incident_assistant/examples/osrm-degraded.json --format json
python -m tools.incident_assistant --input tools/incident_assistant/examples/api-offline.json
python -m tools.incident_assistant --input tools/incident_assistant/examples/unclear.json
python -m tools.incident_assistant --input docs/operations/evidence/during-packet.json
~~~

Expect map_latency, roads_health, api_ready, gather and route_trace respectively. In text output an asterisk marks the supporting rows. Read their age, units and provider before opening the linked guide. Reports return a suspected service, potential impact, alternative explanation and one approved check. Insufficient evidence is a successful analysis. Invalid files exit with code 2. A failed model request returns a valid report marked rules_fallback.

## Sources and units

| Source | Meaning and limitations |
|---|---|
| [Schema](../../tools/incident_assistant/schemas/incident.json) | Single JSON object up to 16 KiB with at most 24 observations. Use neutral IDs and enums. Duplicate keys and IDs, extra fields and malformed counts are invalid. |
| [Collector](../../tools/incident_assistant/collect.py) | Reads only one selected local profile. foodapp uses 127.0.0.1 port 19090, foodapp36 uses port 19096. No proxy, redirects or arbitrary query options. |
| [Telemetry](../../core/telemetry.py) | The route gauge represents qualifying failures in a process-local 30-second window. A restart resets it. The assistant names this signal route_alert. A firing alert itself must be confirmed in Prometheus. |
| Counts | Prometheus counter increases over 30 seconds are rounded estimates. Do not treat them as exact event logs. Fixture counts come from synthetic events. Absence of a sample does not mean zero. |
| Ages | Seconds before the observation instant. A sample older than 30 seconds only provides history. A replay is evaluated relative to the time of that packet. |
| Health and releases | Readiness, comparison against a prior build, explicit missing credentials and OSRM health require an independently verified signal. The live metrics collector does not invent these. A single snapshot may abstain after recovery. |
| [Alert rules](../../ops/prometheus/rules.yml) | Compare scrape status with readiness. Check the [local profile](../../ops/local-monitoring/rules.yml) before using the other dashboard. |

The collector does not parse arbitrary logs. For a new replay, project verified numeric facts into the schema using a local ID for each observation. Omit coordinates, inputs, URLs, headers and raw support codes. Never feed a log folder to this tool.

### Live collection

Use an existing healthy, isolated Phase 3 lab with Monitor or Full enabled. See [Phase 3](../PHASE-3.md) for ports, setup and recovery. During an authorized drill use a second terminal. In PowerShell 7 save one packet in a fresh private output directory. The example creates a unique file under TEMP.

~~~powershell
$file = Join-Path $env:TEMP ("foodapp-" + [guid]::NewGuid() + ".json")
$packet = python -m tools.incident_assistant.collect --profile foodapp
if ($LASTEXITCODE -ne 0) { throw 'No valid local snapshot' }
$packet | Set-Content -LiteralPath $file -Encoding utf8NoBOM
python -m tools.incident_assistant --input $file
~~~

For a no-network replay, replace the collector command with `python -m tools.incident_assistant.collect --input docs/operations/evidence/during-packet.json`. A missing Prometheus service produces a collection error. The CLI itself continues to accept validated files.

### Local model

Default rules mode makes no network request. Optional local mode uses only `127.0.0.1:11474/api/chat` and the installed `qwen3-vl:2b-instruct` model in text mode. A separate Ollama session with its own prepared models directory is required. The tool never pulls weights, starts a server or uses an account. Use only a trusted loopback service. For a separate PowerShell window with the installed runtime on PATH, set the paths to your own isolated storage.

~~~powershell
$env:OLLAMA_HOST = "127.0.0.1:11474"
$env:OLLAMA_NO_CLOUD = "1"
$env:OLLAMA_NOPRUNE = "1"
$env:OLLAMA_NUM_PARALLEL = "1"
$env:OLLAMA_MODELS = "D:\24C02\FoodApp-local\phase-4\models"
ollama serve
~~~

Keep that terminal open, then run the following in the backend terminal.

~~~powershell
python -m tools.incident_assistant --mode local --input tools/incident_assistant/examples/tomtom-partial.json
~~~

Inspect `source` and `fallback_reason`. The model receives validated observation IDs, kinds, values and ages. It never receives answer labels, local file names, chat text, device details or credentials. An unsupported answer falls back to rules. Stop only the dedicated server you started when finished. On low-memory machines keep the model and the Compose lab in different sessions.

## Operator references

- [Generic and OSRM routing](routing.md) and [TomTom drill](../runbooks/tomtom-partial.md)
- [Chat ranking and fallback](chat.md) and [authentication](auth.md)
- [Missing or contradictory telemetry](telemetry.md) and [release recovery](../runbooks/release-recovery.md)

Follow runbooks manually. Use synthetic accounts and never switch a shared environment as part of an assistant test.
