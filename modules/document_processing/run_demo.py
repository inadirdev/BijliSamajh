"""Print normalized bill extraction data without importing Flask."""

import argparse
import json

from modules.document_processing.bill_parser import parse_bill


def main():
    parser = argparse.ArgumentParser(description="Extract common labelled fields from a supported PDF bill.")
    parser.add_argument("pdf_path", help="Path to a local PDF bill")
    args = parser.parse_args()
    print(json.dumps(parse_bill(args.pdf_path), indent=2))


if __name__ == "__main__":
    main()
