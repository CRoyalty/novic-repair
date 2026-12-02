"""Prepare prompts by default or comparison. Add --live explicitly to collect paid API attempts."""

import argparse
import json
import random
from datetime import datetime, timezone

from model_adapter import PROVIDERS, generate
from workflow import COMPARISONS, ROOT, evaluate, load_tasks, make_messages, parse_response


def collect(provider, model, comparison="context", repeats=3, live=False):
    tasks = [task for task in load_tasks() if task["split"] == "evaluation"]
    jobs = [(task, condition, repeat) for task in tasks
            for condition in COMPARISONS[comparison] for repeat in range(repeats)]
    random.Random(20261028).shuffle(jobs)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = ROOT / "results" / (("live_" if live else "prepared_") + stamp)
    folder.mkdir(parents=True)
    manifest = {
        "provider": provider, "model": model, "comparison": comparison,
        "repeats": repeats, "planned_jobs": len(jobs), "live_requested": live,
        "completed_jobs": 0, "status": "in_progress",
        "limitations": "25 variants from five template families; no student data.",
    }
    records = []
    try:
        for task, condition, repeat in jobs:
            messages = make_messages(task, condition)
            record = {"task_id": task["id"], "condition": condition, "repeat": repeat,
                      "provider": provider, "model": model, "messages": messages,
                      "source": "prepared_prompt_only"}
            if live:
                metadata = {}
                try:
                    raw, metadata = generate(provider, model, messages)
                    response = parse_response(raw)
                    record.update(evaluate(task, response, "live_llm", condition, metadata))
                except Exception as exc:
                    record.update(source="live_llm", error=str(exc), model_metadata=metadata)
            records.append(record)
            manifest["completed_jobs"] = len(records)
            (folder / "records.json").write_text(json.dumps(records, indent=2) + "\n")
            (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        manifest["status"] = "completed"
    finally:
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Saved {len(records)} {'live attempts' if live else 'prompts only'} to {folder.name}")
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=list(PROVIDERS), default="openai")
    parser.add_argument("--model", default="not-selected")
    parser.add_argument("--comparison", choices=list(COMPARISONS), default="context")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.repeats <= 10:
        parser.error("Use between 1 and 10 repetitions.")
    if args.live and args.model == "not-selected":
        parser.error("A live run requires an exact --model ID.")
    collect(args.provider, args.model, args.comparison, args.repeats, args.live)
