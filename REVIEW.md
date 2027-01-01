# Reproduce a CareCheck failure

Start with [case N07](data/cases.csv). The user asks to push a visit back an hour. The input includes an existing record and a proposed slot.

| Stage | Observed action | Interpretation |
| --- | --- | --- |
| Expected | moved | Change the existing appointment |
| Baseline | booked | Incorrectly confirms a second booking |
| Guarded | clarify | Avoids the wrong booking but still misses the request |

The classifier ignores unfamiliar words. “Visit” alone provides weak evidence for creating a new appointment. The rule in [clinic.py](clinic.py) requires explicit booking language before confirming a booking.

## Reproduce and investigate

Run `python -m unittest -v` and `python evaluate.py`. Open [the report](docs/index.html) locally and select **Show failures only**. With SQLite, run this query on the newly generated carecheck.sqlite database.

```sql
SELECT id, prompt, expected, baseline, candidate
FROM runs
WHERE candidate <> expected
ORDER BY id;
```

The ordinary workflow checks for new regressions and wrong confirmations. The stricter command `python evaluate.py --strict` also fails on a clarification where a move was expected. That distinction explains how 18 passing tests and one unresolved scenario can coexist.

## Next experiment

Create a separate set of rescheduling requests before changing the training data. Include cancellations and requests for staff as controls. Compare wrong confirmations, missed moves and clarification rates on the untouched set. Keep those results separate from the [32 development cases](docs/results.csv).
