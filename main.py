import importlib.util
import subprocess
import sys
from pathlib import Path

# module importable -> spécification pip
REQUIREMENTS = {
    "pandas": "pandas>=2.0",
    "openpyxl": "openpyxl>=3.1",
}


def ensure_dependencies() -> None:
    """Installe les packages manquants avant l'import du package processing."""
    missing = [spec for mod, spec in REQUIREMENTS.items() if importlib.util.find_spec(mod) is None]
    if missing:
        subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])


ensure_dependencies()

from processing import ProcessingPipeline  # noqa: E402

# =============================================================== PARAMÈTRES

INPUT_ROOT = Path("/Users/waelaalilou/Documents/work/axa/d_catfiles_test_processing")
# Les résultats sont écrits dans OUTPUT_ROOT/<processing>_<YYYYMMDD>/ (ex. o_processing/fx_20261202/)
OUTPUT_ROOT = Path("/Users/waelaalilou/Documents/work/axa/o_processing")

# Fichier MCET (taux de change), utilisé par le processing "fx"
MCET_PATH = Path("/Users/waelaalilou/Documents/work/axa/d_catfiles_test_processing/MEX/"
                 "Market Consistent Economic Targets - Q3 2026.xlsx")

# Processing à appliquer : "reformat_group" | "fx" | "rescale" | "merge"
PROCESSING = "fx"

# Entité -> périls à traiter, ex. {"MEX": ["CF"], "FRA": ["TE"]}
# Pour "merge" : entité -> {péril fusionné: [sous-périls]}, plusieurs groupes possibles par entité,
#   ex. {"MEX": {"CF": ["GL", "IND"], "YY": ["A", "B"]}, "BEL": {"CF": ["GL", "IND"]}}
#   (dans chaque groupe, le 1er sous-péril garde ses EVENTID, les suivants sont décalés)
TARGETS = {
    "MEX": ["GL", "IND"],
}

# Paramètres de chaque processing : seuls ceux du processing choisi sont utilisés.
PARAMS = {
    "reformat_group": {},
    "fx": {
        "from": "USD",
        "to": "MXN",
        "mcet": MCET_PATH,
        # "rate": 18.5,   # optionnel : taux saisi à la main, le MCET n'est alors pas lu
    },
    "rescale": {
        "factor": 0.2,
    },
    "merge": {
        # nom du pool file fusionné ; {currency} est lue dans le nom des fichiers sources
        "pool_name": "f2_MM_{entity}_{entity}_{target}_{target}_000000_{currency}_pool_property.csv",
        # "currency": "EUR",           # optionnel : force la devise du nom du pool file
        # "eventid_offset": 100000000, # optionnel : décalage des EVENTID (sinon calculé)
    },
}

DRY_RUN = False     # True : affiche ce qui serait fait, sans rien écrire
OVERWRITE = False   # True : remplace un dossier <entité>/<péril> déjà présent dans le dossier de sortie

# ===============================================================

if __name__ == "__main__":
    ProcessingPipeline(
        input_root=INPUT_ROOT,
        output_root=OUTPUT_ROOT,
        processing=PROCESSING,
        targets=TARGETS,
        params=PARAMS[PROCESSING],
        dry_run=DRY_RUN,
        overwrite=OVERWRITE,
    ).run()
