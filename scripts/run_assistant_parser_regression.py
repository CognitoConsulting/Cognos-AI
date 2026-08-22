"""Run assistant parser regression checks without touching the database.

This script protects the lessons learned during pilot testing. When a field phrase
is fixed once, add it here so future parser changes do not accidentally break it.

Usage from the repository root:

    python scripts/run_assistant_parser_regression.py

The script imports the backend parser directly and exits with a non-zero status if
any expected intent, field, missing field, or calculated quantity changes.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from app.services.assistant_parser import parse_message  # noqa: E402


@dataclass(frozen=True)
class ParserRegressionCase:
    name: str
    message: str
    expected_intent: str
    expected_confidence: str | None = None
    expected_validation_status: str | None = None
    expected_next_action: str | None = None
    expected_data: dict[str, Any] = field(default_factory=dict)
    expected_missing_fields: list[str] | None = None
    expected_missing_contains: list[str] = field(default_factory=list)
    notes: str = ""


REGRESSION_CASES: list[ParserRegressionCase] = [
    ParserRegressionCase(
        name="complete slab casting",
        message="Tower A slab casting 35 cum completed today",
        expected_intent="progress",
        expected_confidence="high",
        expected_validation_status="needs_confirmation",
        expected_next_action="ask_confirmation",
        expected_data={
            "activity": "slab casting",
            "quantity": 35.0,
            "unit": "cum",
            "location": "Tower A",
            "work_item_type": "slab",
        },
        expected_missing_fields=[],
    ),
    ParserRegressionCase(
        name="non-standard chajja casting with compact dimensions",
        message="chajja casting 2x2x.5 done at Tower A",
        expected_intent="progress",
        expected_validation_status="missing_information",
        expected_next_action="ask_missing_information",
        expected_data={
            "activity_candidate": "chajja casting",
            "work_item_type": "chajja casting",
            "work_item_count": 1.0,
            "calculated_quantity": 2.0,
            "calculated_unit": "cum",
            "location": "Tower A",
        },
        expected_missing_contains=["activity"],
        notes=(
            "Parser alone treats chajja as a candidate activity. Project knowledgebase "
            "validation can later map it to the official client activity."
        ),
    ),
    ParserRegressionCase(
        name="footing count and dimensions volume",
        message="3 footings casting done at Tower A size 2x2x.5",
        expected_intent="progress",
        expected_confidence="high",
        expected_validation_status="needs_confirmation",
        expected_next_action="ask_confirmation",
        expected_data={
            "activity": "footing casting",
            "quantity": 3.0,
            "unit": "nos",
            "location": "Tower A",
            "work_item_type": "footing",
            "work_item_count": 3.0,
            "calculated_quantity": 6.0,
            "calculated_unit": "cum",
        },
        expected_missing_fields=[],
    ),
    ParserRegressionCase(
        name="column count asks for dimensions",
        message="Column casting 4 nos done at Tower A",
        expected_intent="progress",
        expected_confidence="medium",
        expected_validation_status="missing_information",
        expected_next_action="ask_missing_information",
        expected_data={
            "activity": "column casting",
            "quantity": 4.0,
            "unit": "nos",
            "location": "Tower A",
            "work_item_type": "column",
            "work_item_count": 4.0,
        },
        expected_missing_contains=["dimensions"],
    ),
    ParserRegressionCase(
        name="column casting labelled dimensions volume",
        message="4 columns cast at Tower A L=0.3 B=0.45 H=3",
        expected_intent="progress",
        expected_confidence="high",
        expected_validation_status="needs_confirmation",
        expected_next_action="ask_confirmation",
        expected_data={
            "activity": "column casting",
            "quantity": 4.0,
            "unit": "nos",
            "location": "Tower A",
            "work_item_type": "column",
            "work_item_count": 4.0,
            "calculated_quantity": 1.62,
            "calculated_unit": "cum",
        },
        expected_missing_fields=[],
    ),
    ParserRegressionCase(
        name="wall casting length height thickness volume",
        message="2 walls casting done at Tower A length 4m height 3m thickness .15m",
        expected_intent="progress",
        expected_confidence="high",
        expected_validation_status="needs_confirmation",
        expected_next_action="ask_confirmation",
        expected_data={
            "activity": "wall casting",
            "quantity": 2.0,
            "unit": "nos",
            "location": "Tower A",
            "work_item_type": "wall",
            "work_item_count": 2.0,
            "calculated_quantity": 3.6,
            "calculated_unit": "cum",
        },
        expected_missing_fields=[],
    ),
    ParserRegressionCase(
        name="master canonical activity floor tiling",
        message="Tower A floor tiling 50 sq m completed",
        expected_intent="progress",
        expected_confidence="high",
        expected_validation_status="needs_confirmation",
        expected_next_action="ask_confirmation",
        expected_data={
            "activity": "floor tiling",
            "quantity": 50.0,
            "unit": "sqm",
            "location": "Tower A",
        },
        expected_missing_fields=[],
    ),
    ParserRegressionCase(
        name="progress missing unit",
        message="Tower A plaster done 50",
        expected_intent="progress",
        expected_confidence="medium",
        expected_validation_status="missing_information",
        expected_next_action="ask_missing_information",
        expected_data={
            "activity": "plastering",
            "quantity": 50.0,
            "location": "Tower A",
        },
        expected_missing_fields=["unit"],
    ),
    ParserRegressionCase(
        name="plural manpower counts",
        message="15 masons and 8 helpers at Tower B today",
        expected_intent="manpower",
        expected_confidence="high",
        expected_validation_status="needs_confirmation",
        expected_next_action="ask_confirmation",
        expected_data={
            "trade_counts.mason": 15,
            "trade_counts.helper": 8,
            "location": "Tower B",
        },
        expected_missing_fields=[],
    ),
    ParserRegressionCase(
        name="material received",
        message="Received 50 bags cement from Ultratech",
        expected_intent="material_received",
        expected_confidence="high",
        expected_validation_status="needs_confirmation",
        expected_next_action="ask_confirmation",
        expected_data={
            "material": "cement",
            "quantity": 50.0,
            "unit": "bags",
        },
        expected_missing_fields=[],
    ),
    ParserRegressionCase(
        name="material issued with purpose/location",
        message="Issued 20 bags cement for Tower A blockwork",
        expected_intent="material_issued",
        expected_confidence="high",
        expected_validation_status="needs_confirmation",
        expected_next_action="ask_confirmation",
        expected_data={
            "material": "cement",
            "quantity": 20.0,
            "unit": "bags",
            "location": "Tower A",
        },
        expected_missing_fields=[],
    ),
    ParserRegressionCase(
        name="professional handling of abusive text",
        message="bsdk",
        expected_intent="irrelevant_or_offensive",
        expected_confidence="high",
        expected_validation_status="rejected",
        expected_next_action="redirect_professionally",
        expected_missing_fields=[],
    ),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Cognos AI assistant parser regressions.")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON results.",
    )
    args = parser.parse_args()

    results = [run_case(case) for case in REGRESSION_CASES]
    failed = [result for result in results if result["status"] == "failed"]

    if args.json:
        print(json.dumps({"results": results, "failed_count": len(failed)}, indent=2))
    else:
        print_human_results(results)

    return 1 if failed else 0


def run_case(case: ParserRegressionCase) -> dict[str, Any]:
    parsed = parse_message(case.message)
    failures: list[str] = []

    check_equal(failures, "intent", parsed.intent, case.expected_intent)
    if case.expected_confidence is not None:
        check_equal(failures, "confidence", parsed.confidence, case.expected_confidence)
    if case.expected_validation_status is not None:
        check_equal(
            failures,
            "validation_status",
            parsed.validation_status,
            case.expected_validation_status,
        )
    if case.expected_next_action is not None:
        check_equal(failures, "next_action", parsed.next_action, case.expected_next_action)

    for field_path, expected_value in case.expected_data.items():
        actual_value = nested_value(parsed.extracted_data, field_path)
        check_equal(failures, f"extracted_data.{field_path}", actual_value, expected_value)

    if case.expected_missing_fields is not None:
        check_equal(
            failures,
            "missing_fields",
            sorted(parsed.missing_fields),
            sorted(case.expected_missing_fields),
        )
    for missing_field in case.expected_missing_contains:
        if missing_field not in parsed.missing_fields:
            failures.append(
                f"missing_fields expected to contain {missing_field!r}, got {parsed.missing_fields!r}"
            )

    return {
        "name": case.name,
        "message": case.message,
        "status": "failed" if failures else "passed",
        "failures": failures,
        "notes": case.notes,
        "parsed": {
            "intent": parsed.intent,
            "confidence": parsed.confidence,
            "validation_status": parsed.validation_status,
            "next_action": parsed.next_action,
            "missing_fields": parsed.missing_fields,
            "extracted_data": parsed.extracted_data,
        },
    }


def nested_value(data: dict[str, Any], field_path: str) -> Any:
    current: Any = data
    for part in field_path.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def check_equal(failures: list[str], label: str, actual: Any, expected: Any) -> None:
    if isinstance(expected, float):
        if not isinstance(actual, (float, int)) or abs(float(actual) - expected) > 0.0001:
            failures.append(f"{label}: expected {expected!r}, got {actual!r}")
        return
    if actual != expected:
        failures.append(f"{label}: expected {expected!r}, got {actual!r}")


def print_human_results(results: list[dict[str, Any]]) -> None:
    passed_count = sum(1 for result in results if result["status"] == "passed")
    print(f"Assistant parser regression: {passed_count}/{len(results)} passed")
    for result in results:
        icon = "PASS" if result["status"] == "passed" else "FAIL"
        print(f"\n[{icon}] {result['name']}")
        print(f"Message: {result['message']}")
        parsed = result["parsed"]
        print(
            "Parsed: "
            f"{parsed['intent']} / {parsed['confidence']} / "
            f"{parsed['validation_status']} / {parsed['next_action']}"
        )
        if result["notes"]:
            print(f"Note: {result['notes']}")
        for failure in result["failures"]:
            print(f"  - {failure}")


if __name__ == "__main__":
    raise SystemExit(main())
