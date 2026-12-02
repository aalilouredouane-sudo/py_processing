"""fx et rescale : multiplication de toutes les pertes (catfiles et pool files) par un facteur.

- fx      : facteur = taux de change lu dans le MCET ; la devise est remplacée dans le nom des fichiers.
- rescale : facteur donné directement ; les noms de fichiers sont conservés.

Les segments / runs éventuels sont parcourus et l'arborescence est reproduite dans output_root.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

import pandas as pd

from ..config import MCET_HEADER_ROW, MCET_SHEET
from ..context import Context
from ..io import is_csv, key_cols, list_files, loss_cols, read_table, to_numeric, total_loss

Renamer = Callable[[str], tuple[str, str]]  # nom -> (nouveau nom, commentaire)


# ---------------------------------------------------------------- moteur commun

def scale_peril(ctx: Context, entity: str, peril: str, factor: float,
                rename: Renamer | None = None) -> None:
    src_dir = ctx.input_root / entity / peril
    out_dir = ctx.claim_output_dir(entity, peril)
    for path in list_files(src_dir):
        rel = path.relative_to(src_dir)
        if not is_csv(path):
            ctx.log(entity, peril, ctx.rel_in(path), "", "IGNORE", comment="pas un .csv")
            continue
        df = read_table(path)
        key_cols(df, path)  # YEAR et EVENTID doivent être présents
        cols = loss_cols(df)
        df = to_numeric(df, cols, path)
        loss_in = total_loss(df, cols)
        df[cols] = df[cols] * factor

        name, comment = rename(path.name) if rename else (path.name, "")
        out = out_dir / rel.parent / name
        ctx.write(df, out)
        ctx.check(entity, peril, ctx.rel_in(path), ctx.rel_out(out),
                  rows_in=len(df), rows_out=len(df), loss_in=loss_in,
                  loss_out=total_loss(df, cols), expected=loss_in * factor, comment=comment)


# ---------------------------------------------------------------- rescale

def prepare_rescale(params: dict) -> dict:
    if "factor" not in params:
        raise ValueError("rescale : renseigne params['factor'] (ex. 0.2)")
    factor = float(params["factor"])
    if factor <= 0:
        raise ValueError(f"rescale : facteur {factor} invalide (doit être > 0)")
    print(f"Facteur de rescale : {factor}")
    return {**params, "factor": factor}


def run_rescale(ctx: Context, entity: str, perils: list[str], params: dict) -> None:
    for peril in perils:
        scale_peril(ctx, entity, peril, params["factor"])


# ---------------------------------------------------------------- fx

def find_mcet(mcet: str | Path) -> Path:
    """Chemin du fichier MCET (.xlsx / .xlsm) donné dans main.py."""
    mcet = Path(mcet)
    if not mcet.is_file():
        raise FileNotFoundError(f"MCET introuvable : {mcet} (indique le chemin complet du fichier)")
    if mcet.suffix.lower() not in (".xlsx", ".xlsm"):
        raise ValueError(f"MCET : {mcet.name} n'est pas un fichier Excel (.xlsx / .xlsm)")
    return mcet


def read_fx_rate(mcet: Path, base: str, target: str) -> float:
    """Taux de la ligne `base`, colonne `target` de l'onglet FX rates (même lecture que le script R)."""
    raw = pd.read_excel(mcet, sheet_name=MCET_SHEET, header=None, skiprows=MCET_HEADER_ROW - 1)
    raw = raw.dropna(axis=1, how="all").dropna(axis=0, how="all")
    header = [str(v).strip() for v in raw.iloc[0]]
    table = raw.iloc[1:].copy()
    table.columns = header
    table = table.set_index(header[0])
    table.index = [str(v).strip() for v in table.index]
    if base not in table.index:
        raise KeyError(f"{mcet.name} : devise {base} absente des lignes de l'onglet {MCET_SHEET}")
    if target not in table.columns:
        raise KeyError(f"{mcet.name} : devise {target} absente des colonnes de l'onglet {MCET_SHEET}")
    rate = pd.to_numeric(pd.Series([table.loc[base, target]]), errors="coerce").iloc[0]
    if pd.isna(rate) or rate <= 0:
        raise ValueError(f"{mcet.name} : taux {base} -> {target} invalide ({table.loc[base, target]!r})")
    return float(rate)


def prepare_fx(params: dict) -> dict:
    for key in ("from", "to"):
        if not params.get(key):
            raise ValueError(f"fx : renseigne params['{key}'] (ex. 'USD')")
    base, target = params["from"].upper(), params["to"].upper()
    if params.get("rate") is not None:
        rate, origin = float(params["rate"]), "saisi dans main.py"
    else:
        if not params.get("mcet"):
            raise ValueError("fx : renseigne params['mcet'] (chemin du fichier MCET) ou params['rate']")
        mcet = find_mcet(params["mcet"])
        rate, origin = read_fx_rate(mcet, base, target), mcet.name
    print(f"Taux de change {base} -> {target} : {rate}  ({origin})")
    return {**params, "from": base, "to": target, "rate": rate}


def currency_renamer(base: str, target: str) -> Renamer:
    """Remplace la devise uniquement dans le nom du fichier, et seulement en tant que mot (_USD_, _USD.csv...)."""
    pattern = re.compile(rf"(?<![A-Za-z]){re.escape(base)}(?![A-Za-z])")

    def rename(name: str) -> tuple[str, str]:
        new, n = pattern.subn(target, name)
        return (new, "") if n else (name, f"{base} absent du nom : nom conservé")
    return rename


def run_fx(ctx: Context, entity: str, perils: list[str], params: dict) -> None:
    rename = currency_renamer(params["from"], params["to"])
    for peril in perils:
        scale_peril(ctx, entity, peril, params["rate"], rename)
