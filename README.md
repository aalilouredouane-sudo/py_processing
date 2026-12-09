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
| `3_aggregation/subperil_aggregator.py` | `subperil_aggregator.R` | Regroupe des sous-périls (ex. GL + IND) dans un péril cible (ex. CF), en décalant les EVENTID |

## Structure des inputs et des outputs (commune aux 3 scripts)

Tous les scripts prennent les mêmes 3 paramètres de base :

```python
INPUT_FOLDER  = Path(...)   # racine des catfiles (même structure que py_aggregation_cat)
OUTPUT_FOLDER = Path(...)   # racine de sortie
TARGETS = {...}             # entités x périls à traiter
```

**Input**, même structure que py_aggregation_cat :

```
<INPUT_FOLDER>/
├── FRA/                              # dossier entité (à n'importe quelle profondeur sous INPUT_FOLDER)
│   ├── CF/                           # péril SANS segments : catfiles directement dans le dossier
│   │   ├── FRA_CF.csv
│   │   └── FRA_CF_pool_property.csv
│   └── TE/                           # péril AVEC segments
│       ├── RL/                       # segment
│       │   └── run1/                 # run
│       │       ├── FRA_TE_RL.csv
│       │       └── FRA_TE_RL_pool_property.csv
│       └── RM/
│           └── run1/
│               └── FRA_TE_RM.csv
└── MEX/
    └── ...
```

- Un dossier entité porte le nom de l'entité et contient au moins un sous-dossier (un par péril). S'il apparaît plusieurs fois, le moins profond est retenu.
- **Catfile** (`.csv`) : colonnes `year`, `eventid`, puis une colonne par LoB.
- **Pool file** : tout fichier dont le nom contient `pool_property`, avec les colonnes `year`, `eventid`, `loss`.
- La casse des noms de colonnes est ignorée (sauf pour le reformat, voir plus bas). Le séparateur `,` ou `;` est détecté (un fichier en `;` a des décimales en `,`).
- Seuls les `.csv` sont lus. Les autres fichiers sont ignorés et ne sont pas copiés.

**Output** : `<OUTPUT_FOLDER>/<entité>/<péril>/[segment/run/]`, avec la même structure. On peut donc le passer tel quel à py_aggregation_cat ou à un autre processing.
- Il ne contient que les entités x périls traités.
- Si un dossier `<entité>/<péril>` existe déjà dans la sortie, il est remplacé. Les autres dossiers ne sont pas touchés.
- Les fichiers sont écrits avec `,` comme séparateur et `.` pour les décimales.

**Vérifications au démarrage** : avant d'écrire quoi que ce soit, le script s'arrête avec un message clair si une entité ou un péril est introuvable, ou si `INPUT_FOLDER` et `OUTPUT_FOLDER` ne sont pas deux dossiers séparés (égaux, ou l'un contient l'autre). Les fichiers d'origine ne peuvent donc jamais être écrasés ni supprimés.

## Paramètres propres à chaque script

**1_reformat/reformat_group_files.py**
- `TARGETS` : entité -> périls, ex. `{"FRA": ["NU", "LB", "CB"]}`
- La règle appliquée dépend du nom du dossier péril (`RULES` : NU, LB, CB). Un péril sans règle provoque une erreur.
- Format attendu des catfiles d'input (les noms de colonnes doivent être écrits exactement ainsi, casse comprise) :

  | Péril | Clés renommées | Colonnes supprimées | Colonnes gardées comme pertes |
  |---|---|---|---|
  | NU | `Trial` → `YEAR`, `EventID` → `EVENTID` | `SD` | le reste (en pratique `Mean`) |
  | LB | `Year` → `YEAR`, `Event ID` → `EVENTID` | `Model_ID`, `origine`, `CountryNaceCode`, `Sectorial_Sector`, `Serial_Sector`, `Sectorial_Cover` | le reste : une colonne par LoB |
  | CB | `Year` → `YEAR`, `Event ID` → `EVENTID` | aucune | le reste : une colonne par LoB |

- Toutes les colonnes de perte doivent être numériques. Sinon, le script s'arrête en indiquant les colonnes en cause : s'il s'agit de colonnes descriptives, il faut les ajouter au `drop` du péril dans `RULES`.
- S'il ne reste qu'une colonne de perte, elle est renommée `AggregatedSTECLoBs`.
- Les pool files sont copiés tels quels.

**2_loss_adjustment/loss_adjustment.py**
- `ADJUSTMENT` : `"fx"` ou `"rescale"`, choisit le retraitement
- `TARGETS` : entité -> périls, ex. `{"MEX": ["GL", "IND"]}` ou `{"UK": ["TE"]}`
- si `fx` :
  - `MCET_PATH` : chemin du fichier MCET (onglet `FX rates`, en-tête ligne 7)
  - `CURRENCY_BASE`, `CURRENCY_TARGET` : ex. `"USD"` → `"MXN"`
- si `rescale` : `RESCALE_RATE`, ex. `0.2`
- Les paramètres de l'autre ajustement sont ignorés.

**3_aggregation/subperil_aggregator.py**
- `TARGETS` : entité -> {péril cible : sous-périls}, ex. `{"MEX": {"CF": ["GL", "IND"]}}`. Plusieurs groupes sont possibles par entité.
- Dans chaque groupe, le 1er sous-péril garde ses EVENTID et les suivants sont décalés de `EVENTID_OFFSET`, `2 x EVENTID_OFFSET`...
- Les sous-périls doivent avoir leurs catfiles directement dans leur dossier (pas de segments) et exactement 1 pool file.
- Sortie : `<OUTPUT_FOLDER>/<entité>/<péril cible>/`, qui contient :
  - les catfiles, avec le sous-péril en suffixe (`..._EURGL.csv`) ;
  - le pool file fusionné `f2_MM_<entité>_<entité>_<cible>_<cible>_000000_<CURRENCY>_pool_property.csv`, trié par year.
- `CURRENCY` : devise dans le nom du pool file fusionné
- `SHIFT_CATFILES` : `True` pour décaler aussi les EVENTID des catfiles (le script R ne décalait que le pool file)

## Différences avec les scripts R

- Les fichiers d'origine ne sont jamais modifiés : chaque script écrit dans un `OUTPUT_FOLDER` distinct.
- Un seul dossier d'input pour tous les scripts, avec la structure de py_aggregation_cat.
- fx : la devise est remplacée uniquement dans le nom du fichier, pas dans tout le chemin.
- reformat : la colonne de perte unique s'appelle `AggregatedSTECLoBs` (au lieu de `AggregatedLobs` pour NU).
- subperil_aggregator : liste de sous-périls quelconque, plusieurs groupes par entité ; les EVENTID des catfiles sont aussi décalés (désactivable).
