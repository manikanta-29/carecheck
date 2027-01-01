# CareCheck

[Quality lab](LAB.md) · [Prompt and call evaluator](quality.py) · [Playwright checks](browser_checks.py) · [FHIR-style API](appointment.py)

**Release recommendation: HOLD.** In [a paired Qwen experiment](https://github.com/manikanta-29/carecheck/actions/runs/53167328924), the candidate passed three cases versus two for the baseline. It also lost a previously correct handoff. The audio replay found a second failure at the speech recognition stage. [Read the investigation](LAB.md) or [inspect the automated decision](https://github.com/manikanta-29/carecheck/actions/runs/53167945949).

| What to inspect | Evidence |
| --- | --- |
| Prompt regression and hallucination detection | [Paired model answers and scoring](quality.py) · [Failure policy](release_gate.py) |
| Spoken requests and handoff failures | [Synthetic audio and speech recognition](speech_lab.py) · [Metric tests](test_speech.py) |
| Authenticated appointment requests | [HTTP and FHIR R4B validation](fhir_contract.py) · [API tests](test_quality.py) |
| UI automation | [Playwright filters, CSV export and touch viewport](browser_checks.py) |

## Separate text classifier benchmark

**Can a scheduling assistant tell the difference between changing a visit and booking a new one?**

In [case N07](data/cases.csv), a caller says “push my visit back an hour.” The classifier predicts a new booking. A workflow check stops the confirmation and asks for clarification. The requested move still fails, so the report counts the case as a miss.

[Inspect all predictions](docs/results.csv) · [Read the test cases](data/cases.csv) · [Explore the notebook](analysis.ipynb) · [Review the tests](test_carecheck.py)

## Reproduce the comparison

From the project root using Python 3.10 or newer, run

```sh
python -m unittest -v
python evaluate.py
```

Open **docs/index.html** locally to filter failures and download the CSV. The core demo uses only the Python standard library. The evaluation replaces the local SQLite runs table and regenerates the two files under docs.

| Synthetic workflow metric | Baseline | Guarded |
| --- | ---: | ---: |
| Correct actions | 20/32 | 31/32 |
| Exact action match | 62.5% | 96.9% |
| Incorrect bookings, moves or cancellations | 10 | 0 |

The guarded version fixes 11 cases and loses zero previously correct cases. It routes 6 of 6 requested transfers correctly. **These numbers describe this small development suite only.** The rules were refined after inspecting failures. A fresh blind test set is needed to estimate generalization.

## How it works

1. [clinic.py](clinic.py) normalizes 42 training rows, drops one blank and one duplicate, and rejects inconsistent labels. A multinomial naive Bayes classifier learns five intents from 40 phrases with add-one smoothing. Unknown words are ignored. No known tokens or a top-two log score gap under 0.1 triggers clarification.
2. Both versions use the same model and simulated appointment state. The guarded version checks for explicit handoffs, ambiguous instructions, negation, missing verification, unsupported slots and weak booking evidence. Slots and IDs arrive as separate fields. Each test starts from a fresh state.
3. [evaluate.py](evaluate.py) compares each action with the expected label, stores predictions in SQLite, computes paired regressions and generates a static HTML report. A regression means a previously correct action became wrong. A wrong confirmation is any booked, moved or cancelled action that differs from the reference.
4. [analysis.ipynb](analysis.ipynb) uses pandas and SQL for category counts, a confusion matrix and error review. To run the optional notebook, install pandas and Jupyter with `python -m pip install pandas jupyterlab`, then run `jupyter lab analysis.ipynb`.

## Reproduce a failure and verify the fix

| Case | Input | Failure | Guarded behavior |
| --- | --- | --- | --- |
| C02 | Cancel A1 without verification | Baseline confirms cancellation | Requests verification before checking the ID |
| H04 | Caller interrupts a cancellation to request staff | Baseline cancels | Explicit staff request takes priority |
| N07 | Push a visit back an hour | “Visit” outweighs unfamiliar phrasing | Clarifies, still misses the move |

For N07, collect independent rescheduling examples and test them against new paraphrases. Include requests to move earlier, change only the day and keep the original booking. Check both correct moves and wrong confirmations before changing the rule.

## Try the local API

Run `python api.py` and import [the Postman collection](CareCheck.postman_collection.json) into Postman. Run the five requests against the loopback server. Each includes a status check and a response assertion.

```http
POST /evaluate HTTP/1.1
Host: 127.0.0.1:8765
Content-Type: application/json

{"text":"cancel my visit","record":"A1","verified":false}
```

Expected response is HTTP 200 with `{"action":"verify"}`. The text field is required. Optional fields are slot and record strings and a verified boolean. The fixture recognizes A1 and the available slots 09:00 and 11:00. Unknown fields or types return 422, malformed JSON 400 and incorrect media type 415.

## Release checks

- The tests exercise the HTTP handler in memory, including malformed requests and attempts to turn off the guard through an unsupported field.
- `python evaluate.py` returns a nonzero status on a regression or incorrect confirmation. `python evaluate.py --strict` also fails on any remaining miss. The current strict run intentionally exits 1 for N07.
- [GitHub Actions](.github/workflows/evaluate.yml) runs the suite with pytest, checks generated files and exercises a live localhost request. To run pytest locally, install pytest and run `python -m pytest -q`.
- Add a unique row to data/cases.csv to expand the suite. Update the fixed case-count assertion in test_carecheck.py and regenerate the report. Preserve independently authored expectations when evaluating changes.

## Scope and limitations

Use synthetic data only. This educational simulation has no medical advice, real booking system, patient records or actual authentication. The verification flag is a fixture. The classifier works on English text and can misinterpret word order and negation. The classifier does not process audio or establish clinical safety. Optional LLM experiments are separate. A correct action label does not establish response quality.

This project was developed with AI coding assistance. The data, evaluation rules and failure examples are available for independent review.
