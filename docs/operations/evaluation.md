# Reproducing the evaluation

## Data separation

The four synthetic development examples exercise a timeout, missing route, credential rejection and insufficient evidence. Use them for revisions. The two rehearsal replays illustrate actual lab observations. The workstation's separate benchmark-v1 bundle contains twelve synthetic cases, the frozen label file, hash lock, first-run predictions and options. Never include the label file in prompts, model context, containers or the app.

The author chose the reference labels. An independent reviewer has not checked them. Two cases each cover directions, chat, identity, release, contradictory observations and missing information. The suite was shuffled with seed 46129. Comparing a model to rules written by the scenario author can favor the rules. Do not treat these labels as real incident root causes. Once inspected, use these cases as regression examples. Use a fresh set for new independent estimates.

## Offline rescoring

Use the backend root. Set the first line to the unpacked directory on your machine. The scoring pass needs no model. Run the timed exercise before inspecting labels.

~~~powershell
$suite = 'D:\24C02\FoodApp-local\phase-4\runs\20261229-1814\artifacts\benchmark-v1'
python -m tools.incident_assistant.evaluate score $suite "$suite\first-run"
$new = Join-Path $env:TEMP ("rules-" + [guid]::NewGuid())
python -m tools.incident_assistant.evaluate rules $suite $new
python -m tools.incident_assistant.evaluate score $suite $new
~~~

For new local predictions, start the [isolated model](README.md#local-model), choose a fresh output directory and replace `rules` with `local` on the prediction command. A score-only pass reads the reference key. Prediction verifies input hashes without reading the answer key. Keep the first run unchanged. Verify the lock digest against the saved evaluation manifest before interpreting results. Output directories are single-use.

A parse failure or timeout is a missed model decision and is counted separately. Service and first check are independently compared with the reference. Correct abstention means returning unknown for one of the two inconclusive cases. The evidence guard requires exactly the decisive IDs computed by rules. It can reject plausible supersets. Do not equate all fallbacks with invented facts.

## Operator exercise

Open the standalone FoodApp-4-Trial.html before reviewing [individual answers](results.md). Use a fresh session and test one participant at a time. The six pairs mix manual and assisted presentation order. One case from each pair is shown in each arm. The same participant never sees a packet twice. All reference keys are embedded for offline scoring, so the trial depends on the participant not inspecting the source. There is no claim of a blinded independent study.

For each screen, inspect the sample times and choose the first safe check. The participant confirms verification before submitting. Pauses belong between cases. Export the JSON at the end. Keep the original responses. Compare median seconds and correct choices per arm, then compare per-pair differences. Report interruptions and wrong answers, including negative results. The six pairs are matched by topic rather than validated difficulty. The exercise does not time production remediation or cloud inference.

## Integrity of the exported packet

The original locked set remains separate. The distribution uses a labels field for the digest of the answer sheet. Its manifest lists each source path and checksum as separate fields. Both the original and exported manifest digests are recorded. All twelve input files, the reference labels and the first-run predictions are byte-identical across the copies. The evaluator accepts both digest field names and rejects a file containing both.
