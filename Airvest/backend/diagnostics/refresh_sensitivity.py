import json
from pathlib import Path

from app.database import SessionLocal
from app.scoring.sensitivity import run_analysis
from app.scoring.confidence import attach_confidence
from app.pipelines.scoring_pipeline import (
    persist_snapshot,
    equivalent,
)

records = json.loads(
    Path("tests/confidence_all.json").read_text(
        encoding="utf-8-sig"
    )
)

old_report = json.loads(
    Path("tests/sensitivity_report.json").read_text(
        encoding="utf-8-sig"
    )
)

settings = old_report["monte_carlo"]

print("Running sensitivity analysis...")

report = run_analysis(
    records,
    iterations=settings["iterations"],
    seed=settings["seed"],
    concentration=settings["concentration"],
)

updated_records = attach_confidence(records, report)

if not equivalent(records, updated_records):
    raise RuntimeError("Confidence regression detected")

print("Confidence regression test passed")

with SessionLocal.begin() as db:
    run_id = persist_snapshot(
        db,
        updated_records,
        report,
        source="sensitivity_v6",
    )

Path("tests/sensitivity_report_v6.json").write_text(
    json.dumps(report, indent=2, allow_nan=False),
    encoding="utf-8",
)

print(f"Completed analysis run {run_id}")

print(json.dumps(
    report["monte_carlo"]["by_category"]["overall"]["SFO"],
    indent=2,
))