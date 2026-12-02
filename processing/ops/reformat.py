"""reformat_group : met les catfiles Group MM (NU, LB, CB...) au format des catfiles Local MM.

Format cible : YEAR, EVENTID, puis une colonne de perte par LoB (nom de la LoB).
S'il n'y a qu'une seule colonne de perte, elle est nommée AggregatedSTECLoBs.
Les règles par péril (colonnes à renommer / supprimer) sont dans config.REFORMAT_RULES.
Les pool files éventuels sont copiés sans modification.
"""
from __future__ import annotations

from ..config import EVENT_COL, KEY_ALIASES, REFORMAT_RULES, SINGLE_LOB_NAME, YEAR_COL
from ..context import Context
from ..io import is_csv, is_pool, key_cols, list_files, loss_cols, read_table, to_numeric, total_loss


def prepare(params: dict) -> dict:
    return params


def check_perils(perils: list[str]) -> None:
    unknown = [p for p in perils if p.upper() not in REFORMAT_RULES]
    if unknown:
        raise ValueError(f"reformat_group : pas de règle pour {unknown} "
                         f"(règles connues : {list(REFORMAT_RULES)}, à compléter dans config.py)")


def reformat_frame(df, peril: str, source):
    rule = REFORMAT_RULES[peril.upper()]
    aliases = {**KEY_ALIASES, **{k.lower(): v for k, v in rule["rename"].items()}}
    df = df.rename(columns={c: aliases.get(c.lower(), c) for c in df.columns})
    drop = {c.lower() for c in rule["drop"]}
    df = df[[c for c in df.columns if c.lower() not in drop]]

    year, event = key_cols(df, source)
    cols = loss_cols(df)
    if not cols:
        raise ValueError(f"{source} : aucune colonne de perte après reformatage")
    df = to_numeric(df, cols, source)
    df = df.rename(columns={year: YEAR_COL, event: EVENT_COL})
    if len(cols) == 1:
        df = df.rename(columns={cols[0]: SINGLE_LOB_NAME})
        cols = [SINGLE_LOB_NAME]
    return df[[YEAR_COL, EVENT_COL, *cols]], cols


def run(ctx: Context, entity: str, perils: list[str], params: dict) -> None:
    for peril in perils:
        src_dir = ctx.input_root / entity / peril
        out_dir = ctx.claim_output_dir(entity, peril)
        for path in list_files(src_dir):
            out = out_dir / path.relative_to(src_dir)
            if not is_csv(path):
                ctx.log(entity, peril, ctx.rel_in(path), "", "IGNORE", comment="pas un .csv")
                continue
            if is_pool(path):
                ctx.copy(path, out)
                ctx.log(entity, peril, ctx.rel_in(path), ctx.rel_out(out), "COPIE",
                        comment="pool file copié sans modification")
                continue
            raw = read_table(path)
            df, cols = reformat_frame(raw, peril, path)
            loss = total_loss(df, cols)
            ctx.write(df, out)
            drop = {c.lower() for c in REFORMAT_RULES[peril.upper()]["drop"]}
            dropped = [c for c in raw.columns if c.lower() in drop]
            ctx.check(entity, peril, ctx.rel_in(path), ctx.rel_out(out),
                      rows_in=len(raw), rows_out=len(df), loss_in=loss, loss_out=loss, expected=loss,
                      comment=f"LoB : {', '.join(cols)}" + (f" ; supprimées : {', '.join(dropped)}" if dropped else ""))
