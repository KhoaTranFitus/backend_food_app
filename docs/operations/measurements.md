# Phase 4 measurements · 29 December 2026

**Decision.** Keep deterministic rules as the default. The small local model missed the 10/12 classification target. One candidate out of twelve passed all publication checks. No improvement in human triage time has been established.

## First run on twelve held-out synthetic packets

| Measure | Rules alone | Raw Qwen response | Displayed response in local mode |
|---|---:|---:|---:|
| Correct service group | 12/12 | 4/12 | 12/12 |
| Correct first check | 12/12 | 3/12 | 12/12 |
| Correct abstentions | 2/2 | 0/2 | 2/2 |
| Incorrect abstentions | 0/10 | 0/10 | 0/10 |
| Missing or unparseable decisions | 0 | 0 | 0 |
| Invented evidence IDs | 0 | 0 | 0 |

Eleven local responses were replaced with the rules result. All of those were structurally valid but unsupported. A zero count of invented IDs does not mean the model used evidence correctly. For example, K002 selected the correct contract check but cited one extra observation. K001 classified the problem as chat, then suggested the latency check for a rate-limit case. K009 matched the exact decision and evidence. [All cases and timings](results.md) · [Machine-readable scores](evidence/scores.json).

| Time measured | Median | Maximum |
|---|---:|---:|
| Rule decision including validation | 0.4942 ms | 0.9527 ms |
| Local path including validation, rule comparison, inference and guard | 2656.24 ms | 4558.14 ms |

The local model load request took 3873.35 ms of wall time before the twelve sequential runs. Model artifacts were already on disk. This is not a cold-machine boot measurement. Python startup, loading the input file and human review are excluded from the table. There is no separate direct inference timing. A sample this small does not describe production latency.

## Reproduction details

- Desktop Windows, Python 3.14.0, Ollama 0.40.24, text only, qwen3-vl:2b-instruct, CPU, three threads, seed 46, temperature 0, context 1536 and output limit 96. Source checkout based on backend `19b5050` and frontend `abf2d3e` with uncommitted Phase 4 additions on `codex/foodapp-reliability`.
- Frozen prompt foodapp-triage-v1, file digests, model options, timestamp and suite digest are in the [evaluation manifest](evidence/evaluation-build.json). The presentation layer later gained an estimate warning. The measured decisions, prompt and score files remain frozen.
- Four development examples guided prompt selection. V1, v2 and v3 passed the combined service, check and exact evidence test on 2, 1 and 0 of four examples respectively. V1 was frozen before the first held-out request. A separate post-run wording experiment accepted 1/4 development cases and did not replace the original run. No reroll of the 12-case score.
- The two historical replays are distinct from all sixteen authored examples. No external model, vendor API or personal data was used. Test results describe this synthetic suite and single model configuration only.

## Availability drill

A single local fault window produced three HTTP 200 responses with missing directions. Time to observed alert after the third failed plan was 4.00 seconds. First complete response after resetting the fixture took 0.022 seconds. Alert clearance took 29.62 seconds relative to the same reset. [Review the conditions and limitations](incident.md).

## Human measurement

Pending. The offline exercise uses six pairs and precomputed rule suggestions. It measures reading and verification time from showing a case to submitting the first check. There is no live inference wait in that exercise. Browser automation verified the form and export only. Never use automated clicks as participant measurements. Report accuracy with time, flag interruptions and avoid generalizing a single participant to an operations team.
