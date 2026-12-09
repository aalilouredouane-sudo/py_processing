"""Reading and writing catfiles / pool files."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .config import FLOAT_FORMAT, POOL_TAG


def read_catfile(path: Path) -> pd.DataFrame:
    """Reads a csv separated by ',' or ';' (a ';' file uses ',' as decimal mark)."""
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline()
    if header.count(";") > header.count(","):
        return pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig")
    return pd.read_csv(path, sep=",", encoding="utf-8-sig")


def write_catfile(df: pd.DataFrame, path: Path) -> None:
    """Writes a csv with ',' separator and '.' decimals, creating the parent folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, float_format=FLOAT_FORMAT)


def find_col(df: pd.DataFrame, name: str, path: Path | str) -> str:
    """Name of column `name` in df, case-insensitive."""
    for c in df.columns:
        if str(c).strip().lower() == name.lower():
            return c
    raise KeyError(f"{path}: column {name} not found (columns: {list(df.columns)})")


def is_pool(path: Path) -> bool:
    return POOL_TAG in path.name


def list_csv(folder: Path) -> list[Path]:
    """All .csv files in the folder and its subfolders (segments / runs), hidden files excluded."""
    return sorted(p for p in folder.rglob("*.csv") if not p.name.startswith((".", "~$")))
