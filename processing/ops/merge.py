"""merge : agrège des sous-périls d'une entité en un péril (ex. GL + IND -> CF).

TARGETS donne, par entité, un ou plusieurs groupes  péril fusionné -> sous-périls :
    {"MEX": {"CF": ["GL", "IND"], "YY": ["A", "B"]}, "BEL": {"CF": ["GL", "IND"]}}
Chaque groupe est traité indépendamment (décalage des EVENTID calculé par groupe).

Pour éviter que les événements des sous-périls se mélangent, les EVENTID sont décalés :
le 1er sous-péril garde ses EVENTID, le i-ème (i = 0, 1, 2...) reçoit EVENTID + i x décalage,
avec décalage = plus petite puissance de 10 strictement supérieure au plus grand EVENTID
(ou params['eventid_offset'] si renseigné). Le décalage est appliqué aux pool files ET aux catfiles.

Sortie dans output_root/<entité>/<target>/ :
- les catfiles de chaque sous-péril, copiés avec le suffixe _<sous-péril> ;
- un pool file unique (concaténation des pool files des sous-périls, triée par YEAR, EVENTID).
Les dossiers des sous-périls présents dans output_root (ex. après un fx) sont supprimés.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from ..config import CURRENCIES, DEFAULT_POOL_NAME
from ..context import Context
from ..io import is_csv, is_pool, key_cols, list_files, loss_cols, read_table, to_numeric, total_loss


def prepare(params: dict) -> dict:
    if "target" in params:
        raise ValueError("merge : 'target' ne se renseigne plus dans PARAMS mais dans TARGETS, "
                         "ex. TARGETS = {'MEX': {'CF': ['GL', 'IND']}}")
    offset = params.get("eventid_offset")
    if offset is not None and int(offset) <= 0:
        raise ValueError("merge : eventid_offset doit être > 0")
    return {"pool_name": DEFAULT_POOL_NAME, **params}


def check_groups(entity: str, groups) -> dict[str, list[str]]:
    """Vérifie les groupes d'une entité et les renvoie sous la forme {péril fusionné: [sous-périls]}."""
    if not isinstance(groups, dict) or not groups:
        raise ValueError(f"merge {entity} : TARGETS['{entity}'] doit être un dictionnaire "
                         f"péril fusionné -> sous-périls, ex. {{'CF': ['GL', 'IND']}} (reçu {groups!r})")
    groups = {str(t): [subs] if isinstance(subs, str) else list(subs) for t, subs in groups.items()}
    used: dict[str, str] = {}
    for target, subs in groups.items():
        if len(subs) < 2:
            raise ValueError(f"merge {entity}/{target} : au moins 2 sous-périls attendus, reçu {subs}")
        if len(set(subs)) != len(subs):
            raise ValueError(f"merge {entity}/{target} : sous-périls en double dans {subs}")
        for sub in subs:
            if sub in used:
                raise ValueError(f"merge {entity} : {sub} est utilisé dans {used[sub]} et dans {target}")
            used[sub] = target
    clash = [t for t in groups if t in used]
    if clash:
        raise ValueError(f"merge {entity} : {clash} est à la fois un péril fusionné et un sous-péril")
    return groups


def run(ctx: Context, entity: str, groups: dict[str, list[str]], params: dict) -> None:
    for target, subperils in groups.items():
        merge_group(ctx, entity, target, subperils, params)


def _detect_currency(files: list[Path]) -> str | None:
    found = set()
    for f in files:
        found |= {tok for tok in re.split(r"[^A-Za-z]+", f.stem) if tok in CURRENCIES}
    return found.pop() if len(found) == 1 else None


def _pool_name(params: dict, entity: str, target: str, files: list[Path]) -> str:
    template = params["pool_name"]
    currency = params.get("currency")
    if "{currency}" in template and not currency:
        currency = _detect_currency(files)
        if currency is None:
            raise ValueError(f"merge {entity} : devise introuvable ou ambiguë dans les noms de fichiers, "
                             f"renseigne params['currency']")
    return template.format(entity=entity, target=target, currency=currency)


def _read(path: Path) -> tuple[pd.DataFrame, str, str, list[str]]:
    df = read_table(path)
    year, event = key_cols(df, path)
    cols = loss_cols(df)
    return to_numeric(df, cols, path), year, event, cols


def merge_group(ctx: Context, entity: str, target: str, subperils: list[str], params: dict) -> None:
    print(f"  {target} <- {' + '.join(subperils)}")

    # ---- lecture des sous-périls
    data = {}  # sous-péril -> {"cat": [(path, df, event, cols)], "pool": [...]}
    for sub in subperils:
        sub_dir = ctx.input_root / entity / sub
        nested = [p for p in list_files(sub_dir) if p.parent != sub_dir and is_csv(p)]
        if nested:
            raise ValueError(f"merge {entity}/{sub} : catfiles dans des sous-dossiers (segments) non gérés : "
                             f"{[ctx.rel_in(p) for p in nested]}")
        data[sub] = {"cat": [], "pool": []}
        for path in list_files(sub_dir, recursive=False):
            if not is_csv(path):
                ctx.log(entity, sub, ctx.rel_in(path), "", "IGNORE", comment="pas un .csv")
                continue
            df, year, event, cols = _read(path)
            data[sub]["pool" if is_pool(path) else "cat"].append((path, df, year, event, cols))

    with_pool = [s for s in subperils if data[s]["pool"]]
    if with_pool and len(with_pool) != len(subperils):
        missing = [s for s in subperils if s not in with_pool]
        raise ValueError(f"merge {entity} : pool file présent pour {with_pool} mais absent pour {missing}. "
                         f"Le pool fusionné serait incomplet.")

    # ---- décalage des EVENTID
    all_items = [it for s in subperils for kind in ("cat", "pool") for it in data[s][kind]]
    if not all_items:
        raise ValueError(f"merge {entity} : aucun catfile trouvé dans {subperils}")
    min_id = min(int(df[event].min()) for _, df, _, event, _ in all_items)
    max_id = max(int(df[event].max()) for _, df, _, event, _ in all_items)
    if min_id < 0:
        raise ValueError(f"merge {entity} : EVENTID négatif trouvé ({min_id})")
    offset = int(params["eventid_offset"]) if params.get("eventid_offset") else 10 ** len(str(max_id))
    if offset <= max_id:
        raise ValueError(f"merge {entity} : eventid_offset ({offset}) <= plus grand EVENTID ({max_id})")
    print(f"  {entity} : plus grand EVENTID = {max_id}, décalage = {offset} "
          f"({', '.join(f'{s} +{i * offset}' for i, s in enumerate(subperils))})")

    out_dir = ctx.claim_output_dir(entity, target)

    # ---- catfiles : décalés et copiés avec le suffixe du sous-péril
    pools = []
    ids: dict[str, set[int]] = {s: set() for s in subperils}
    for i, sub in enumerate(subperils):
        shift = i * offset
        for path, df, year, event, cols in data[sub]["cat"]:
            df = df.copy()
            df[event] = df[event] + shift
            ids[sub].update(int(e) for e in pd.unique(df[event]))
            out = out_dir / f"{path.stem}_{sub}{path.suffix}"
            ctx.write(df, out)
            loss = total_loss(df, cols)
            ctx.check(entity, target, ctx.rel_in(path), ctx.rel_out(out), len(df), len(df), loss, loss, loss,
                      comment=f"EVENTID +{shift}")
        for path, df, year, event, cols in data[sub]["pool"]:
            df = df.copy()
            df[event] = df[event] + shift
            ids[sub].update(int(e) for e in pd.unique(df[event]))
            pools.append((path, df, year, event, cols, shift))

    # ---- pool file fusionné
    if pools:
        _, first, year0, event0, _, _ = pools[0]
        ref = {c.lower(): c for c in first.columns}
        frames = []
        for path, df, *_ in pools:
            if {c.lower() for c in df.columns} != set(ref):
                raise ValueError(f"merge {entity} : colonnes de {path.name} {list(df.columns)} "
                                 f"différentes de {list(first.columns)}")
            frames.append(df.rename(columns={c: ref[c.lower()] for c in df.columns})[list(first.columns)])
        merged = (pd.concat(frames, ignore_index=True)
                  .sort_values([year0, event0], kind="stable").reset_index(drop=True))

        name = _pool_name(params, entity, target, [p for p, *_ in all_items])
        out = out_dir / name
        ctx.write(merged, out)
        cols = loss_cols(merged)
        loss_in = sum(total_loss(df, c) for _, df, _, _, c, _ in pools)
        rows_in = sum(len(df) for _, df, *_ in pools)
        ctx.check(entity, target, " + ".join(ctx.rel_in(p) for p, *_ in pools), ctx.rel_out(out),
                  rows_in, len(merged), loss_in, total_loss(merged, cols), loss_in,
                  comment="pool files fusionnés")

    # ---- contrôle : aucun EVENTID commun à deux sous-périls après décalage
    overlap = sum(len(ids[a] & ids[b]) for i, a in enumerate(subperils) for b in subperils[i + 1:])
    ctx.log(entity, target, " + ".join(subperils), ctx.rel_out(out_dir), "OK" if overlap == 0 else "KO",
            comment=f"EVENTID communs entre sous-périls après décalage : {overlap}")

    # ---- suppression des dossiers des sous-périls dans la sortie
    for sub in subperils:
        stale = ctx.output_root / entity / sub
        if stale.exists():
            ctx.remove_dir(stale)
            ctx.log(entity, sub, "", ctx.rel_out(stale), "SUPPR",
                    comment=f"dossier du sous-péril supprimé de la sortie (fusionné dans {target})")

