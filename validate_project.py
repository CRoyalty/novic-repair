"""Rerun real offline checks; never fill in missing LLM or student results."""

import json
from collections import Counter
from datetime import datetime, timezone

from baseline import baseline
from safe_python import check
from workflow import ROOT, evaluate, load_tasks


def validate():
    tasks = load_tasks()
    checks, records = [], []
    for task in tasks:
        cases = task["visible_tests"] + task["heldout_tests"]
        checks.append({"task_id": task["id"], "original": check(task["buggy_code"], cases),
                       "reference": check(task["reference_code"], cases)})
        if task["split"] == "evaluation":
            records.append(evaluate(task, baseline(task), "mutation_baseline"))
    category_counts = Counter(task["category"] for task in tasks)
    summary = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(), "tasks": len(tasks),
        "evaluation_tasks": len(records), "development_tasks": len(tasks) - len(records),
        "case_specifications": sum(len(t["visible_tests"]) + len(t["heldout_tests"]) for t in tasks),
        "reference_tasks_all_pass": sum(item["reference"]["all_passed"] for item in checks),
        "faulty_tasks_detected": sum(not item["original"]["all_passed"] for item in checks),
        "baseline_tasks_all_heldout_pass": sum(item["heldout"]["all_passed"] is True for item in records),
        "task_families": dict(category_counts), "live_llm_results": 0, "survey_responses": 0,
        "evidence_boundary": "Executed offline validation and mutation baseline; not LLM context-comparison evidence.",
    }
    folder = ROOT / "results"
    folder.mkdir(exist_ok=True)
    (folder / "offline_validation.json").write_text(json.dumps(checks, indent=2) + "\n")
    (folder / "offline_baseline.json").write_text(json.dumps(records, indent=2) + "\n")
    (folder / "summary_v2.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    validate()
