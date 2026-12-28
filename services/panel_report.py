"""Read only aggregate evaluation results on web requests."""
import json
from pathlib import Path


def load_panel(folder):
    try:
        root = Path(folder)/"panel"
        path = root/"results.json"
        extended = root/"extended.json"
        if extended.exists() and extended.stat().st_mtime >= path.stat().st_mtime:
            path = extended
        panel = json.loads(path.read_text(encoding="utf8"))
        if not panel["counts"]["eligible"] or not panel["selected"]:
            return None
        for split in ("validation","future","unseen"):
            run = panel[split]
            if not run["test"] or not run["scores"] or not run["cities"]:
                return None
        return panel
    except (OSError, ValueError, KeyError, TypeError):
        return None
