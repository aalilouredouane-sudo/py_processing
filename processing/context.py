"""Contexte d'exécution : dossiers, mode simulation, écritures et journal des contrôles."""
from __future__ import annotations

import math
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd

from .config import ABS_TOL, REL_TOL
from .io import write_table


@dataclass
class Context:
    input_root: Path
    output_root: Path
    processing: str
    dry_run: bool = False
    overwrite: bool = False
    records: list[dict] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    # ------------------------------------------------------------ chemins
    def rel_in(self, path: Path) -> str:
        return path.relative_to(self.input_root).as_posix()

    def rel_out(self, path: Path) -> str:
        return path.relative_to(self.output_root).as_posix()

    # ------------------------------------------------------------ écritures
    def claim_output_dir(self, entity: str, peril: str) -> Path:
        """Dossier de sortie <entité>/<péril> : refusé s'il existe déjà, sauf overwrite=True (il est alors vidé)."""
        out = self.output_root / entity / peril
        if out.exists():
            if not self.overwrite:
                raise FileExistsError(f"{out} existe déjà. Supprime-le ou mets overwrite=True.")
            print(f"  [overwrite] {self.rel_out(out)} existant : il sera remplacé")
            if not self.dry_run:
                shutil.rmtree(out)
        return out

    def write(self, df: pd.DataFrame, path: Path) -> None:
        if not self.dry_run:
            write_table(df, path)

    def copy(self, src: Path, dst: Path) -> None:
        if not self.dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    def remove_dir(self, path: Path) -> None:
        if not self.dry_run:
            shutil.rmtree(path)

    # ------------------------------------------------------------ journal
    def log(self, entity: str, peril: str, source: str, output: str, status: str,
            rows_in=None, rows_out=None, loss_in=None, loss_out=None,
            expected=None, comment: str = "") -> None:
        self.records.append({
            "timestamp": self.timestamp, "processing": self.processing,
            "entity": entity, "peril": peril, "source": source, "output": output,
            "rows_in": rows_in, "rows_out": rows_out,
            "loss_in": loss_in, "loss_out": loss_out, "loss_expected": expected,
            "status": status, "comment": comment,
        })
        print(f"  [{status:^7}] {entity}/{peril}  {source}  ->  {output or '-'}"
              + (f"  ({comment})" if comment else ""))

    def check(self, entity: str, peril: str, source: str, output: str,
              rows_in: int, rows_out: int, loss_in: float, loss_out: float,
              expected: float, comment: str = "") -> None:
        """Contrôle : même nombre de lignes et perte totale = perte attendue."""
        ok = rows_in == rows_out and math.isclose(loss_out, expected, rel_tol=REL_TOL, abs_tol=ABS_TOL)
        self.log(entity, peril, source, output, "OK" if ok else "KO",
                 rows_in, rows_out, loss_in, loss_out, expected, comment)

    def records_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.records)
