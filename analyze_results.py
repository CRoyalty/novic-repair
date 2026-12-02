"""summerizes live model output. Describe live results by exact model and condition; exclude demos and prompts."""

import argparse
import json
from collections import defaultdict
from statistics import mean


def summarize(records):
    grouped = defaultdict(lambda: defaultdict(list))
    excluded = 0
    for record in records:
        if record.get("source") != "live_llm":
            excluded += 1
            continue
        metadata = record.get("model_metadata", {})
        provider = metadata.get("provider") or record.get("provider", "unknown")
        model = metadata.get("requested_model") or record.get("model", "unknown")
        grouped[(provider, model, record["condition"])][record["task_id"]].append(record)
    output = []
    for (provider, model, condition), tasks in sorted(grouped.items()):
        scores = []
        attempts = [item for values in tasks.values() for item in values]
        for values in tasks.values():
            scores.append(mean(float(value.get("heldout", {}).get("all_passed") is True) for value in values))
        output.append({
            "provider": provider, "model": model, "condition": condition,
            "tasks": len(tasks), "attempts": len(attempts),
            "mean_task_success": mean(scores),
            "transport_or_format_failures": sum("error" in row for row in attempts),
            "unsupported_evaluations": sum(row.get("heldout", {}).get("status") == "unsupported" for row in attempts),
            "needs_context": sum(row.get("response", {}).get("status") == "needs_context" for row in attempts),
        })
    return {"groups": output, "excluded_non_llm_records": excluded,
            "interpretation": "Descriptive pilot only. Report evaluator coverage and failures separately. Repetitions are not independent tasks; shared templates further limit inference."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("records")
    args = parser.parse_args()
    with open(args.records) as stream:
        print(json.dumps(summarize(json.load(stream)), indent=2))
