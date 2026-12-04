"""Layout-specific parser. Owner: Nadir Hussain.

Public contract (frozen):
    parse_bill(file_path) -> {"bill": {...}, "review_required": [...],
                              "errors": [...], "extraction_metadata": {...}}
Never set verified=true here.
"""


def parse_bill(file_path):
    raise NotImplementedError
