import importlib.util
import subprocess
import sys
from pathlib import Path

# importable module -> pip specification
REQUIREMENTS = {
    "pandas": "pandas>=2.0",
    "openpyxl": "openpyxl>=3.1",
}


def ensure_dependencies() -> None:
    """Installs missing packages before importing the processing package."""
    missing = [spec for mod, spec in REQUIREMENTS.items()
               if importlib.util.find_spec(mod) is None]
    if missing:
        subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])


ensure_dependencies()

from processing import ProcessingPipeline  # noqa: E402

# ================================================================= PARAMETERS

# Root of the catfiles (same layout as py_aggregation_cat: <entity>/<peril>/[segment/run/]*.csv)
INPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles")
# Output root: results are written to OUTPUT_FOLDER/<entity>/<peril>/ (must be separate from INPUT_FOLDER)
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles_processed")

PROCESSING = "fx"   # "reformat" | "fx" | "rescale" | "aggregation" | "france_cyber_merge" | "xl_merge"

# entity -> perils to process, or "ALL" for every peril of the entity, e.g. {"MEX": ["GL"], "XL": "ALL"}
# for "aggregation": entity -> {target peril: [sub-perils]}, e.g. {"MEX": {"CF": ["GL", "IND"]}}
TARGETS = {
    "MEX": ["GL", "IND"],
}

# Parameters of each processing: only those of the chosen processing are used
PARAMS = {
    "reformat": {},   # rules per peril: RULES in processing/config.py
    "fx": {
        "mcet": Path(r"C:/Users/XXX/.../Market Consistent Economic Targets - Q3 2026.xlsx"),  # only for conversions without "rate"
        # "<entity>": every peril of the entity, "<entity>/<peril>": that peril only (has priority)
        # no "rate": rate read from the MCET; "rate": fixed rate. from / to also rename the files.
        "conversions": {
            "MEX": {"from": "USD", "to": "MXN"},
            # "XL/TE": {"from": "USD", "to": "EUR", "rate": 0.92},
        },
    },
    "rescale": {
        # "<entity>": every peril of the entity, "<entity>/<peril>": that peril only (has priority)
        "rates": {
            "UK/TE": 0.2,
        },
    },
    "aggregation": {
        "currency": {"MEX": "MXN", "FRA": "EUR", "XL": "EUR"},  # needed only for groups with pool files
        "eventid_offset": 100000000,   # 2nd sub-peril: +1 x offset, 3rd: +2 x offset...
        "shift_catfiles": True,        # False: only the pool file is shifted, as in the R script
    },
    "france_cyber_merge": {   # e.g. TARGETS = {"FRA": ["CB"]}, on raw files (before reformat)
        "shares": {"SA": 1.0, "SA_MUT": 0.89, "MUTUELLE": 1.0},   # LOB = sum(LOB_<suffix> x share)
    },
    "xl_merge": {   # e.g. TARGETS = {"XL": ["NU", "LB", "CB"]}, on reformatted files
        "subentities": ["XLI", "XLR"],              # catfiles recognised by this token in their name
        "parts": {"CB": ["013100", "033100"]},       # CB: first party and third party merged separately
    },
}

# =================================================================

if __name__ == "__main__":
    ProcessingPipeline(
        input_folder=INPUT_FOLDER,
        output_folder=OUTPUT_FOLDER,
        processing=PROCESSING,
        targets=TARGETS,
        params=PARAMS[PROCESSING],
    ).run()
