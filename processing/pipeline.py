"""Orchestration : choix du processing, vérifications préalables, exécution, journal."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable

import pandas as pd

from .config import LOG_NAME
from .context import Context
from .ops import merge, reformat, scale


@dataclass(frozen=True)
class Processing:
    prepare: Callable[[dict], dict]                       # contrôle / enrichit les paramètres (ex. lit le taux FX)
    run: Callable[[Context, str, list[str], dict], None]  # traite une entité
    description: str


PROCESSINGS: dict[str, Processing] = {
    "reformat_group": Processing(reformat.prepare, reformat.run,
                                 "mise au format Local MM des périls Group MM"),
    "fx": Processing(scale.prepare_fx, scale.run_fx, "conversion de devise"),
    "rescale": Processing(scale.prepare_rescale, scale.run_rescale, "rescale des pertes"),
    "merge": Processing(merge.prepare, merge.run, "agrégation de sous-périls"),
}


class ProcessingPipeline:
    def __init__(self, input_root: Path, output_root: Path, processing: str,
                 targets: dict, params: dict | None = None,
                 dry_run: bool = False, overwrite: bool = False):
        self.input_root = Path(input_root)
        # dossier de sortie réel : OUTPUT_ROOT/<processing>_<YYYYMMDD>
        self.output_root = Path(output_root) / f"{processing}_{date.today():%Y%m%d}"
        self.processing = processing
        # merge : {entité: {péril fusionné: [sous-périls]}} ; autres : {entité: [périls]}
        self.targets = dict(targets)
        self.params = dict(params or {})
        self.dry_run = dry_run
        self.overwrite = overwrite

    # ------------------------------------------------------------ vérifications avant tout traitement
    def _validate(self) -> Processing:
        if self.processing not in PROCESSINGS:
            raise ValueError(f"processing '{self.processing}' inconnu. Choix : {list(PROCESSINGS)}")
        if not self.input_root.is_dir():
            raise FileNotFoundError(f"input_root introuvable : {self.input_root}")
        out, inp = self.output_root.resolve(), self.input_root.resolve()
        if out == inp or inp in out.parents:
            raise ValueError(f"le dossier de sortie {self.output_root} ne doit pas être dans input_root "
                             f"(le dossier d'input reste intact) : choisis un OUTPUT_ROOT en dehors")
        if not self.targets:
            raise ValueError("targets est vide")

        if self.processing == "merge":
            self.targets = {e: merge.check_groups(e, g) for e, g in self.targets.items()}
            inputs = {e: [s for subs in g.values() for s in subs] for e, g in self.targets.items()}
        else:
            for entity, perils in self.targets.items():
                if isinstance(perils, dict):
                    raise ValueError(f"{self.processing} : TARGETS['{entity}'] doit être une liste de périls")
            self.targets = {e: [p] if isinstance(p, str) else list(p) for e, p in self.targets.items()}
            inputs = self.targets

        missing = []
        for entity, perils in inputs.items():
            if not perils:
                raise ValueError(f"aucun péril indiqué pour {entity}")
            for peril in perils:
                if not (self.input_root / entity / peril).is_dir():
                    missing.append(f"{entity}/{peril}")
        if missing:
            raise FileNotFoundError(f"dossier(s) absent(s) de {self.input_root} : {missing}")

        if self.processing == "reformat_group":
            for perils in self.targets.values():
                reformat.check_perils(perils)
        return PROCESSINGS[self.processing]

    # ------------------------------------------------------------ exécution
    def run(self) -> pd.DataFrame:
        proc = self._validate()
        mode = "SIMULATION (rien n'est écrit)" if self.dry_run else "EXÉCUTION"
        print(f"=== {self.processing} : {proc.description} — {mode}")
        print(f"    input  : {self.input_root}\n    output : {self.output_root}")
        params = proc.prepare(self.params)

        ctx = Context(self.input_root, self.output_root, self.processing,
                      dry_run=self.dry_run, overwrite=self.overwrite)
        for entity, perils in self.targets.items():
            print(f"--- {entity} : {', '.join(perils)}" if isinstance(perils, list) else f"--- {entity}")
            proc.run(ctx, entity, perils, params)

        records = ctx.records_frame()
        self._write_log(records)
        self._summary(records)
        return records

    def _write_log(self, records: pd.DataFrame) -> None:
        if self.dry_run or records.empty:
            return
        path = self.output_root / LOG_NAME
        path.parent.mkdir(parents=True, exist_ok=True)
        records.to_csv(path, mode="a", header=not path.exists(), index=False)

    def _summary(self, records: pd.DataFrame) -> None:
        counts = records["status"].value_counts().to_dict() if not records.empty else {}
        print("=== Bilan : " + ", ".join(f"{k} {v}" for k, v in counts.items()))
        if counts.get("KO"):
            print("!!! Des contrôles sont KO : voir la colonne status de " + LOG_NAME)
        if not self.dry_run:
            print(f"    Journal : {self.output_root / LOG_NAME}")
