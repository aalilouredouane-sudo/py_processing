"""Lecture / écriture des catfiles et repérage des colonnes."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .config import CATFILE_EXT, EVENT_COL, POOL_TAG, YEAR_COL

_SEPARATORS = (",", ";", "\t", "|")


def detect_sep(path: Path) -> str:
    """Séparateur le plus fréquent de la ligne d'en-tête."""
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        header = f.readline()
    counts = {sep: header.count(sep) for sep in _SEPARATORS}
    sep = max(counts, key=counts.get)
    return sep if counts[sep] else ","


def read_table(path: Path) -> pd.DataFrame:
    """Lit un csv : séparateur détecté, décimale ',' acceptée quand le séparateur est ';'."""
    sep = detect_sep(path)
    df = pd.read_csv(path, sep=sep, decimal="," if sep == ";" else ".",
                     encoding="utf-8-sig", float_precision="round_trip")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def write_table(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)


def is_csv(path: Path) -> bool:
    return path.suffix.lower() == CATFILE_EXT


def is_pool(path: Path) -> bool:
    return POOL_TAG in path.name.lower()


def list_files(directory: Path, recursive: bool = True) -> list[Path]:
    """Fichiers du dossier (hors fichiers cachés et fichiers temporaires Excel), triés."""
    it = directory.rglob("*") if recursive else directory.iterdir()
    return sorted(p for p in it
                  if p.is_file() and not p.name.startswith((".", "~$")))


def find_col(df: pd.DataFrame, name: str, source: Path | str = "") -> str:
    """Nom réel de la colonne `name` (insensible à la casse) ; erreur si absente ou en double."""
    matches = [c for c in df.columns if c.lower() == name.lower()]
    if len(matches) != 1:
        raise ValueError(f"{source} : colonne {name} {'absente' if not matches else 'en double'} "
                         f"(colonnes : {list(df.columns)})")
    return matches[0]


def key_cols(df: pd.DataFrame, source: Path | str = "") -> tuple[str, str]:
    return find_col(df, YEAR_COL, source), find_col(df, EVENT_COL, source)


def loss_cols(df: pd.DataFrame) -> list[str]:
    """Toutes les colonnes hors YEAR / EVENTID."""
    keys = {YEAR_COL.lower(), EVENT_COL.lower()}
    return [c for c in df.columns if c.lower() not in keys]


def to_numeric(df: pd.DataFrame, cols: list[str], source: Path | str = "") -> pd.DataFrame:
    """Convertit les colonnes de pertes en nombres ("1,5" accepté) ; erreur si une valeur n'est pas un nombre."""
    df = df.copy()
    for c in cols:
        if pd.api.types.is_numeric_dtype(df[c]):
            continue
        text = df[c].astype("string").str.strip().str.replace(",", ".", regex=False)
        values = pd.to_numeric(text, errors="coerce")
        bad = values.isna() & text.notna() & (text != "")
        if bad.any():
            raise ValueError(f"{source} : la colonne '{c}' contient des valeurs non numériques "
                             f"(ex. {df.loc[bad, c].iloc[0]!r}). Si c'est une colonne descriptive, "
                             f"ajoute-la dans 'drop' de REFORMAT_RULES (config.py).")
        df[c] = values
    return df


def total_loss(df: pd.DataFrame, cols: list[str]) -> float:
    return float(np.nansum(df[cols].to_numpy(dtype=float))) if cols else 0.0
