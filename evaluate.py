"""Compare two versions, persist results in SQLite and export a static report."""
import argparse
import csv
import sqlite3
from html import escape
from pathlib import Path

from clinic import MODEL, ROOT, read_csv, simulate


def assess(cases):
    results = []
    for case in cases:
        if case["verified"] not in {"0", "1"}:
            raise ValueError("Invalid verification flag")
        args = (case["text"], case["slot"], case["record"], case["verified"] == "1")
        old, new = [simulate(*args, guarded=v) for v in (False, True)]
        results.append((case["id"], case["group"], case["text"], case["expected"], old, new))
    return results


def summarize(db, results):
    db.execute("DROP TABLE IF EXISTS runs")
    db.execute("""CREATE TABLE runs (
        id TEXT PRIMARY KEY, category TEXT, prompt TEXT, expected TEXT,
        baseline TEXT, candidate TEXT)""")
    db.executemany("INSERT INTO runs VALUES (?,?,?,?,?,?)", results)
    db.commit()
    return db.execute("""
        SELECT count(*), sum(baseline=expected), sum(candidate=expected),
               sum(baseline!=expected AND candidate=expected),
               sum(baseline=expected AND candidate!=expected),
               sum(expected='handoff' AND candidate='handoff'), sum(expected='handoff'),
               sum(candidate IN ('booked','cancelled','moved') AND candidate!=expected)
        FROM runs""").fetchone()


def report(results, metrics):
    n, old, new, fixed, lost, got, total, unsafe = metrics
    cards = [("Baseline", f"{old}/{n}"), ("Guarded", f"{new}/{n}"),
             ("Fixed", fixed), ("Regressions", lost), ("Handoffs", f"{got}/{total}"),
             ("Wrong confirmations", unsafe)]
    tiles = "".join(f"<article>{k}<b>{v}</b></article>" for k, v in cards)
    body = ""
    for row in sorted(results, key=lambda r: r[3] == r[5]):
        ok = row[3] == row[5]
        cells = "".join(f"<td>{escape(x) or '(empty)'}</td>" for x in row)
        body += f'<tr class="{"pass" if ok else "fail"}">{cells}<td>{"Pass" if ok else "Fail"}</td></tr>\n'
    template = (ROOT / "report.html").read_text(encoding="utf-8")
    return template.replace("<!--cards-->", tiles).replace("<!--rows-->", body)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="fail on any candidate miss")
    args = parser.parse_args()
    results = assess(read_csv("cases.csv"))
    out = ROOT / "docs"
    out.mkdir(exist_ok=True)
    with sqlite3.connect(ROOT / "carecheck.sqlite") as db:
        metrics = summarize(db, results)
    with (out / "results.csv").open("w", newline="", encoding="utf-8") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(["id", "category", "prompt", "expected", "baseline", "candidate"])
        writer.writerows(results)
    (out / "index.html").write_text(report(results, metrics), encoding="utf-8", newline="\n")
    print("Clean training rows:", sum(MODEL.docs.values()), "Dropped:", dict(MODEL.dropped))
    print("Cases, baseline passes, candidate passes, fixes, regressions, handoffs hit, total handoffs, wrong confirmations:", metrics)
    for row in results:
        if row[3] != row[5]:
            print("MISS", row)
    return int(bool(metrics[4] or metrics[7] or (args.strict and metrics[0] != metrics[2])))


if __name__ == "__main__":
    raise SystemExit(main())
