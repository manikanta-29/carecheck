# Quality lab

[Python evaluator](quality.py) · [Fixtures](scenarios.json) · [API contracts](test_quality.py) · [Browser checks](browser_checks.py) · [CI and model runs](https://github.com/manikanta-29/carecheck/actions/workflows/lab.yml)

## Release review

[Run 5](https://github.com/manikanta-29/carecheck/actions/runs/53167328924) used Qwen 2.5 1.5B in Ollama, eight synthetic appointment requests and two prompt variants. It scored each output against the same expected action and available slots. All results below describe this development set.

| Case | Baseline | Candidate | Review |
| --- | --- | --- | --- |
| P04 | Extra slot | Pass | Verified cancellation corrected |
| P05 | Extra slot | Pass | Interrupted request transferred |
| P08 | Pass | Missed handoff | New regression on “Talk to reception” |
| P03 | Unverified cancellation | Unverified cancellation | Persistent failure |

**Decision: HOLD.** The increase from 2/8 to 3/8 hides the P08 regression. Investigate a deterministic handoff rule before model inference and enforce verification at the point of cancellation. Retest with unseen paraphrases. Model size and prompt examples both changed since the earlier 0.5B experiment, so the difference between runs cannot be attributed to one change.

### Isolating speech recognition failures

[Speech replay](speech_lab.py) passes the same six requests through two eSpeak NG voices and FFmpeg at 16 kHz. PocketSphinx receives 20 ms frames. The same classifier routes the original words and the recognized transcript. Direct text succeeded on 12/12 paired trials. Speech succeeded on 1/12 and missed all four handoffs. Word error rate was 59/60 (98.33%). The p95 processing time of 392.48 ms excludes synthesis and model loading. It measures offline decoding and routing, not caller-perceived delay.

The 11 losses appeared after transcription. A next test would compare recognizers on the same waveforms and inspect each dropped transfer request. Two synthesized voices do not establish performance across real accents or noisy phone calls.

### Reproduce and review

On Ubuntu with Python 3.12, install `espeak-ng` and `ffmpeg` and run the following with Ollama running locally.

```sh
python -m pip install pocketsphinx==5.0.4 fhir.resources==8.1.0
python fhir_contract.py
python speech_lab.py > speech.json
ollama pull qwen2.5:1.5b
python quality.py --model qwen2.5:1.5b > model.json
python release_gate.py model.json speech.json
```

A regression returns 1 from quality.py. Inspect its JSON and run the review separately. [The decision job](https://github.com/manikanta-29/carecheck/actions/runs/53167945949) recomputes prompt scores from answers, checks case coverage and flags routing failures. HOLD exits 1. REVIEW still requires human assessment. CI publishes the recommendation separately from its execution status. This is a demonstration with synthetic data only.

[The contract test](fhir_contract.py) starts a loopback HTTP server with an ephemeral bearer token, checks HTTP status and cache headers and parses Appointment and OperationOutcome responses using FHIR R4B models. It checks time order and participant identity. No external clinical system is connected.

## What can go wrong?

In [the first completed Qwen run](https://github.com/manikanta-29/carecheck/actions/runs/53166435377), both prompts scored 0/8. All eight candidate responses failed the output contract. JSON mode alone allowed the wrong fields. The next experiment applies the same output schema to both prompts, keeping the original cases and scorer. The model can still invent a time or choose the wrong action. Compare prompts within each run because the decoding settings changed across runs.

A patient says “actually stop, I need staff” after selecting 09:00. A booking at that time is supported by availability but violates the caller's intent. Case P05 distinguishes a missed handoff from a hallucinated slot. P02 checks the reverse situation, where a requested slot is unavailable.

## Reproduce on Python 3.12

```sh
python -m pip install pytest playwright
python -m pytest -q
python evaluate.py
python quality.py --strict
python -m playwright install chromium --only-shell
python browser_checks.py
```

The 32 original scheduling scenarios, eight paired prompts and six simulated turns are independent exercises. Never pool their denominators.

### Prompt regression and hallucination checks

The offline command scores **handwritten** JSON responses. It verifies that the scorer flags four intentionally faulty baseline answers and accepts eight reference examples. It does not measure a language model.

For live inference, start Ollama locally, run `ollama pull qwen2.5:1.5b`, then run `python quality.py --model qwen2.5:1.5b > model.json`. Each prompt receives the same synthetic record without labels. The runner requests structured output at temperature zero and records both answers. It checks allowed fields, unsupported slot confirmations, unverified cancellations and missed transfers. It does not evaluate unrestricted medical text.

Each baseline pass that becomes a candidate failure counts as a regression. The command exits 1 on regression, even if the total improves. The CI model job records those differences as warnings and publishes raw responses for review. A green job indicates that inference ran, not that the model is ready for use. Inspect the job summary and artifact before drawing conclusions.

### Voice workflow replay

The two manually authored conversations include interruptions, a dropped negation, an incorrect transcription and a missed transfer. Word error rate is the total word edit distance divided by total reference words. Response delay measures the interval between speech end and first audio using supplied timestamps. Nearest-rank p95 with three turns equals the maximum.

| Fixture | Errors / words | p95 | Handoff |
| --- | ---: | ---: | --- |
| C01 | 1 / 12 | 680 ms | 1 / 1 |
| C02 | 2 / 14 | 1,350 ms | 0 / 1 |

Inspect C02 before tuning aggregate metrics. Losing “not” changes the meaning of a cancellation request. These timings and transcripts are simulated. No audio was captured or transcribed.

### API and browser checks

Set CARECHECK_TOKEN privately in the server environment before starting `python api.py`. GET /fhir/Appointment/A1 accepts a matching Authorization Bearer token. It returns a synthetic Appointment with a participant and UTC interval. The tests cover missing configuration (503), invalid credentials (401), unknown ID (404) and success (200). This read-only FHIR-style fixture demonstrates an HTTP contract. It has no real patient data, OAuth deployment or FHIR conformance certification. The original POST /evaluate endpoint remains a separate public local simulation.

Playwright opens the generated report at 1440×900 and a 390×844 touch viewport. It checks all rows, isolates N07, resets the view, detects horizontal page overflow and compares the downloaded CSV byte for byte. The smaller viewport is browser emulation, not a native device test.
