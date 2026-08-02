import sys

LANGUAGE_CONFIG = {
    "python": {
        "extensions": [".py"],
        "run_cmd": lambda filepath: [sys.executable, filepath],
        "executor": "subprocess",
    },
    "sql": {
        "extensions": [".sql"],
        "run_cmd": None,
        "executor": "sqlite_inmemory",
    },
}


def detect_language(filepath: str) -> str | None:
    for lang, cfg in LANGUAGE_CONFIG.items():
        if any(filepath.endswith(ext) for ext in cfg["extensions"]):
            return lang
    return None