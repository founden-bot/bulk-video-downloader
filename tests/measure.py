"""The same public videos asked for on this machine twice: from their sites alone, then with the API behind them. Run by
hand on a cloud server (.github/workflows/measure.yml); it uses the credits of SUPRSONIC_API_KEY."""

import csv
import os
import subprocess
import sys
import time
from pathlib import Path

LINKS = Path(__file__).with_name("links.txt")


def run(out, *options):
    began = time.monotonic()
    subprocess.run([sys.executable, "-m", "bulk_video_downloader", str(LINKS), "-o", out, *options])
    with open(f"{out}/report.csv", newline="") as file:
        return {row["link"]: row for row in csv.DictReader(file)}, time.monotonic() - began


def cell(row):
    if row["status"] != "done":
        return "refused: " + row["error"].partition(": ")[2][:90]
    return f"{row['size_mb']} MB, " + ("free" if row["source"] == "site" else f"through the API, {row['credits']} credits")


alone, first = run("alone", "--free-only")
helped, second = run("helped")
rows = ["| Video | From its site alone | With a key |", "|---|---|---|"]
rows += [f"| {link} | {cell(alone[link])} | {cell(helped[link])} |" for link in alone]
for name, got, took in (("From their sites alone", alone, first), ("With a key", helped, second)):
    done = [row for row in got.values() if row["status"] == "done"]
    rows.append(f"\n{name}: {len(done)} of {len(got)} in {took:.0f} s, {sum(int(row['credits']) for row in got.values())} credits.")
print("\n".join(rows))
if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
    Path(summary).write_text("\n".join(rows))
