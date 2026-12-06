"""Run the standalone bill and meter calculations against a JSON case."""

import argparse
import json

from modules.analysis.bill_analysis import analyze_bill
from modules.analysis.history_comparison import compare_bills
from modules.analysis.meter_tracker import analyze_meter_readings


def main():
    parser = argparse.ArgumentParser(description="Run BijliSamajh analysis on a sample JSON case.")
    parser.add_argument("case_path", help="Path to a JSON file with bills and optional meter tracker fields")
    args = parser.parse_args()
    with open(args.case_path, encoding="utf-8") as case_file:
        case = json.load(case_file)
    bills = compare_bills(case.get("bills", []))
    analysis = analyze_bill(bills[-1], bills[:-1]) if bills else None
    output = {
        "history": bills,
        "bill_analysis": analysis,
        "meter_analysis": analyze_meter_readings(case.get("readings", []), case.get("target_units"), case.get("cycle_end_date")),
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
