"""Save Progress: reads and writes the clinic data as a JSON file.

The file is written to a temporary file first and then swapped in, so a
crash in the middle of saving cannot leave a half-written data file.
"""
import json
import os
import tempfile


def load(path):
    """Return the saved data as a dict, or None if there is no file yet."""
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save(path, data):
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=folder, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
