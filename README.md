# py_processing

Python code that performs all the processing for the MM process.

Conversion en Python des scripts R de retraitement des catfiles Man-Made.
Chaque script est indépendant : on ouvre le fichier, on renseigne les **inputs utilisateur** en haut, puis on le lance.

```
pip install -r requirements.txt
python 2_loss_adjustment/loss_adjustment.py
```

## Familles de retraitement

Les scripts sont rangés par famille, selon ce que le retraitement change. Les dossiers sont numérotés dans l'ordre habituel du process : mise au format, puis ajustement des pertes, puis agrégation.

```
py_processing/
├── 1_reformat/            # change le FORMAT des fichiers (colonnes)
│   └── reformat_group_files.py
├── 2_loss_adjustment/     # change le MONTANT des pertes (multiplication par un facteur)
│   └── loss_adjustment.py         # ADJUSTMENT = "fx" ou "rescale"
└── 3_aggregation/         # change la STRUCTURE des dossiers (fusion de périls)
    └── subperil_aggregator.py
```

Un nouveau retraitement va dans la famille qui lui correspond. On ne crée une nouvelle famille que s'il ne rentre dans aucune.
Chaque script reste autonome : il n'importe rien des autres dossiers.

| Script Python | Script R d'origine | Ce qu'il fait |
|---|---|---|
| `1_reformat/reformat_group_files.py` | `Reformat_Nuclear/Liability/Cyber_files.R` | Met les catfiles Group MM (NU, LB, CB) au format Local MM : `YEAR, EVENTID`, une colonne par LoB (`AggregatedSTECLoBs` s'il n'y en a qu'une) |
| `2_loss_adjustment/loss_adjustment.py` | `from_USD_to_MXN.R` + `UK_Exposure_Rescale.R` | Multiplie les pertes par un facteur : `fx` = taux de change du MCET (la devise est remplacée dans le nom des fichiers), `rescale` = taux de rescale (noms conservés) |
| `3_aggregation/subperil_aggregator.py` | `subperil_aggregator.R` | Regroupe des sous-périls (GL + IND par défaut) dans un péril cible (CF), en décalant les EVENTID |

## Inputs de chaque script

**1_reformat/reformat_group_files.py**
- `PERIL` : `"NU"`, `"LB"` ou `"CB"`
- `INPUT_FOLDER` : dossier des catfiles Group MM du péril
- `OUTPUT_FOLDER` : dossier de sortie (par défaut `INPUT_FOLDER/newformat`, comme en R)

**2_loss_adjustment/loss_adjustment.py**
- `ADJUSTMENT` : `"fx"` ou `"rescale"`, choisit le retraitement
- `INPUT_FOLDER`, `OUTPUT_FOLDER` : dossier des catfiles, dossier de sortie (doit être différent),
  ex. `.../MEX/GL` → `.../20261016_fx/MEX/GL`, ou `.../UK/TE/base case` → `.../UK/TE/20_rescale`
- si `fx` :
  - `MCET_PATH` : chemin du fichier MCET (onglet `FX rates`, en-tête ligne 7)
  - `CURRENCY_BASE`, `CURRENCY_TARGET` : ex. `"USD"` → `"MXN"`
- si `rescale` : `RESCALE_RATE`, ex. `0.2`

Les paramètres de l'autre ajustement sont ignorés.

**3_aggregation/subperil_aggregator.py**
- `INPUT_FOLDER` : dossier contenant les entités (`<INPUT_FOLDER>/<ENTITÉ>/<SOUS-PÉRIL>/`)
- `OUTPUT_FOLDER` : le résultat est écrit dans `<OUTPUT_FOLDER>/<ENTITÉ>/<TARGET_PERIL>/`
- `ENTITIES` : entités à traiter (celles qui n'ont pas tous les sous-périls sont ignorées)
- `SUBPERILS` : sous-périls à regrouper ; le 1er garde ses EVENTID, les suivants sont décalés de `EVENTID_OFFSET`, `2 x EVENTID_OFFSET`...
- `TARGET_PERIL`, `CURRENCY` : utilisés dans le nom du pool file fusionné
- `SHIFT_CATFILES` : `True` pour décaler aussi les EVENTID des catfiles (le script R ne décalait que le pool file)

## Différences avec les scripts R

- Les fichiers d'origine ne sont jamais modifiés : chaque script écrit dans un `OUTPUT_FOLDER` distinct.
- fx : la devise est remplacée uniquement dans le nom du fichier, pas dans tout le chemin.
- reformat : la colonne de perte unique s'appelle `AggregatedSTECLoBs` (au lieu de `AggregatedLobs` pour NU).
- subperil_aggregator : liste de sous-périls quelconque ; les EVENTID des catfiles sont aussi décalés (désactivable).
