
from openpyxl import load_workbook
from pathlib import Path

file_path = Path("data/rewdp_metadata/metadata_ultimate.xlsx")

if not file_path.exists():
    print("File not found:", file_path.resolve())
    raise SystemExit

workbook = load_workbook(file_path, read_only=True, data_only=True)
sheet = workbook.active

print("\nTOTAL ROWS:", sheet.max_row)
print("TOTAL COLUMNS:", sheet.max_column)

headers = [
    cell.value for cell in next(sheet.iter_rows(min_row=1, max_row=1))
]

print("\nALL 46 COLUMN NAMES:")
for index, header in enumerate(headers, start=1):
    print(f"{index}. {header}")

print("\nFIRST 5 HOUSEHOLD RECORDS:")
for row_number, row in enumerate(
    sheet.iter_rows(min_row=2, max_row=6, values_only=True),
    start=1
):
    print(f"\n--- HOUSEHOLD RECORD {row_number} ---")

    for header, value in zip(headers, row):
        if value is not None:
            print(f"{header}: {value}")

workbook.close()
