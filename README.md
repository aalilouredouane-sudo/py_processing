# py_processing

Python code that performs all the processing for the MM process.

Conversion en Python des scripts R de retraitement des catfiles Man-Made. Même organisation que py_aggregation_cat : un `main.py` qui contient les paramètres du run, et un package `processing/`.

```
pip install -r requirements.txt     # ou laisser main.py installer les packages manquants
python main.py
```

## Processings

| `PROCESSING` | Famille | Script R d'origine | Ce qu'il fait |
|---|---|---|---|
| `"reformat"` | format | `Reformat_Nuclear/Liability/Cyber_files.R` | Met les catfiles Group MM (NU, LB, CB) au format Local MM : `YEAR, EVENTID`, une colonne par LoB (`AggregatedSTECLoBs` s'il n'y en a qu'une) |
| `"fx"` | ajustement des pertes | `from_USD_to_MXN.R` | Multiplie les pertes par le taux de change du MCET et remplace la devise dans le nom des fichiers |
| `"rescale"` | ajustement des pertes | `UK_Exposure_Rescale.R` | Multiplie les pertes par un taux de rescale ; les noms de fichiers sont conservés |
| `"aggregation"` | agrégation | `subperil_aggregator.R` | Regroupe des sous-périls (ex. GL + IND) dans un péril cible (ex. CF), en décalant les EVENTID |
| `"france_cyber_merge"` | format | — (nouveau) | Fusionne les colonnes par entité juridique d'une LoB (ex. FRA / CB : `LOB = LOB_SA + 89% LOB_SA_MUT + LOB_MUTUELLE`) |

Un run applique un seul processing.

## Paramètres (main.py)

```python
INPUT_FOLDER  = Path(...)   # racine des catfiles (même structure que py_aggregation_cat)
OUTPUT_FOLDER = Path(...)   # racine de sortie, séparée de INPUT_FOLDER
PROCESSING = "fx"           # "reformat" | "fx" | "rescale" | "aggregation" | "france_cyber_merge"

TARGETS = {"MEX": ["GL", "IND"]}              # entité -> périls
# pour "aggregation" : entité -> {péril cible : [sous-périls]}
# TARGETS = {"MEX": {"CF": ["GL", "IND"]}, "FRA": {"CONSTRUCTION": ["CONSTR_INTL", "CONSTR_NA"]}}

PARAMS = {
    "reformat": {},                                              # règles par péril : RULES dans processing/config.py
    "fx": {"mcet": Path(...), "from": "USD", "to": "MXN"},
    "rescale": {"rate": 0.2},
    "aggregation": {"currency": {"MEX": "MXN", "FRA": "EUR"},
                    "eventid_offset": 100000000, "shift_catfiles": True},
    "france_cyber_merge": {"shares": {"SA": 1.0, "SA_MUT": 0.89, "MUTUELLE": 1.0}},
}
```

Seuls les paramètres du processing choisi sont utilisés. Un paramètre manquant ou inconnu (faute de frappe) arrête le script.

## Structure des inputs et des outputs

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

D'où viennent les catfiles :

| Source | Périls | Contenu |
|---|---|---|
| Outil terrorisme & conflagration | TE, IND, GL | 1 catfile + 1 catfile pool_property |
| Outil multiline | tous (ex. IND/GL de XL, construction) | 1 catfile, sans pool |
| Group MM | NU, LB, CB | format Group MM, à passer dans `reformat` |

**Output** : `<OUTPUT_FOLDER>/<entité>/<péril>/[segment/run/]`, avec la même structure. On peut donc le passer tel quel à py_aggregation_cat ou à un autre processing.
- Il ne contient que les entités x périls traités.
- Si un dossier `<entité>/<péril>` existe déjà dans la sortie, il est remplacé. Les autres dossiers ne sont pas touchés.
- Les fichiers sont écrits avec `,` comme séparateur et `.` pour les décimales.

**Sécurités** : avant d'écrire quoi que ce soit, le script s'arrête avec un message clair si une entité ou un péril est introuvable, si `TARGETS` ou `PARAMS` sont mal remplis, ou si `INPUT_FOLDER` et `OUTPUT_FOLDER` ne sont pas deux dossiers séparés (égaux, ou l'un contient l'autre). Les fichiers d'origine ne peuvent donc jamais être écrasés ni supprimés.

## Détail des processings

### reformat
- La règle appliquée dépend du nom du dossier péril (`RULES` dans `processing/config.py`). Un péril sans règle provoque une erreur. Pour ajouter un péril, ajouter une entrée dans `RULES`.
- Format attendu des catfiles d'input (les noms de colonnes doivent être écrits exactement ainsi, casse comprise) :

  | Péril | Clés renommées | Colonnes supprimées | Colonnes gardées comme pertes |
  |---|---|---|---|
  | NU | `Trial` → `YEAR`, `EventID` → `EVENTID` | `SD` | le reste (en pratique `Mean`) |
  | LB | `Year` → `YEAR`, `Event ID` → `EVENTID` | `Model_ID`, `origine`, `CountryNaceCode`, `Sectorial_Sector`, `Serial_Sector`, `Sectorial_Cover` | le reste : une colonne par LoB |
  | CB | `Year` → `YEAR`, `Event ID` → `EVENTID` | aucune | le reste : une colonne par LoB |

- Toutes les colonnes de perte doivent être numériques. Sinon le script s'arrête en indiquant les colonnes en cause : s'il s'agit de colonnes descriptives, il faut les ajouter au `drop` du péril dans `RULES`.
- S'il ne reste qu'une colonne de perte, elle est renommée `AggregatedSTECLoBs`.
- Les pool files sont copiés tels quels.

### fx et rescale
- Pool file : la colonne `loss` est multipliée. Catfile : toutes les colonnes sauf `year` (ou `*yearid*`) et `eventid`.
- `fx` : le taux est lu dans le MCET (onglet `FX rates`, en-tête ligne 7, ligne = devise `from`, colonne = devise `to`). La devise est remplacée dans le nom du fichier (simple remplacement de texte : toute occurrence de `from` dans le nom est remplacée).
- `rescale` : facteur `rate` (> 0), noms de fichiers conservés.
- Les segments et runs sont parcourus et leur arborescence est reproduite.

### aggregation
- `TARGETS` : entité -> {péril cible : sous-périls}. Plusieurs groupes sont possibles par entité. Un sous-péril ne peut appartenir qu'à un seul groupe.
- Dans chaque groupe, le 1er sous-péril garde ses EVENTID et les suivants sont décalés de `eventid_offset`, `2 x eventid_offset`... Tous les EVENTID d'entrée doivent être inférieurs à `eventid_offset`.
- Dans un groupe, soit tous les sous-périls ont un pool file (outil T&C), soit aucun (outil multiline). Un mélange arrête le script : dans py_aggregation_cat, le pool file remplace la somme des catfiles, donc un pool fusionné partiel ferait disparaître des sous-périls.
- Format d'input :
  - les catfiles sont directement dans le dossier du sous-péril (pas de segments) : au moins 1 catfile et 0 ou 1 pool file ;
  - catfile : colonne `eventid` obligatoire, les autres colonnes sont gardées telles quelles ;
  - pool file : colonnes `year` et `eventid` obligatoires, et les mêmes colonnes dans tous les sous-périls du groupe.
- Tous les fichiers d'un groupe sont lus et vérifiés avant que quoi que ce soit ne soit écrit pour ce groupe.
- Sortie `<OUTPUT_FOLDER>/<entité>/<péril cible>/` :
  - les catfiles, avec le sous-péril en suffixe (`..._EURGL.csv`) ;
  - s'il y a des pool files, le pool fusionné `f2_MM_<entité>_<entité>_<cible>_<cible>_000000_<devise>_pool_property.csv`, trié par year.
- `currency` : entité -> devise, utilisée dans le nom du pool fusionné. Obligatoire pour toute entité qui a des pool files, ignorée pour les groupes sans pool.
- `shift_catfiles` : `True` pour décaler aussi les EVENTID des catfiles (le script R ne décalait que le pool file).

### france_cyber_merge
- Cas d'usage : FRA / CB (en principe 2 catfiles par dossier, first party `*CB_01_013100_*` et third party `*CB_01_013300_*` ; un autre nombre de catfiles affiche un avertissement). S'applique sur les fichiers bruts, **avant** le reformat.
- Format d'input : `Year`, `Event ID`, puis une colonne de perte par LoB et par entité juridique, nommée `<LOB>_<suffixe>` avec un suffixe de `shares` (`SA`, `SA_MUT`, `MUTUELLE`).
- Pour chaque LoB : `<LOB> = <LOB>_SA x 100% + <LOB>_SA_MUT x 89% + <LOB>_MUTUELLE x 100%` (taux dans `shares`). Le suffixe le plus long est testé en premier (`_SA_MUT` avant `_SA`).
- Un suffixe absent pour une LoB compte pour 0. Une colonne de perte sans suffixe connu arrête le script.
- Sortie : les colonnes clés inchangées (`Year`, `Event ID`) + une colonne par LoB, mêmes noms de fichiers. Les pool files sont copiés tels quels.
- Vérification : total des pertes en sortie = total pondéré des pertes en entrée. Tous les fichiers sont lus et calculés avant toute écriture.

## Structure du code

```
py_processing/
├── main.py                  # paramètres du run + ProcessingPipeline(...).run()
├── requirements.txt
└── processing/
    ├── __init__.py          # classes exposées par le package
    ├── config.py            # constantes : RULES du reformat, SINGLE_LOB_NAME, POOL_TAG, onglet MCET, nom du pool fusionné
    ├── reader.py            # lecture / écriture des csv : read_catfile, write_catfile, find_col, list_csv, is_pool
    ├── folders.py           # arborescence : find_entity_folder, check_output_folder, new_output_dir
    ├── pipeline.py          # ProcessingPipeline : choisit la classe selon PROCESSING et la lance
    ├── base.py              # BaseProcessing : squelette commun (vérifications, boucle sur les entités x périls)
    ├── reformat.py          # Reformat(BaseProcessing)
    ├── loss_adjustment.py   # LossAdjustment(BaseProcessing) -> FxConversion, Rescale
    ├── aggregation.py       # SubperilAggregation(BaseProcessing)
    └── france_cyber_merge.py # FranceCyberMerge(BaseProcessing)
```

**`BaseProcessing.run()`** :
1. `check()` : dossiers input / output séparés, entités et périls présents, `TARGETS` bien formé (`iter_targets()`, `make_job()`), paramètres complets ;
2. `prepare()` : une fois, avant le premier traitement (ex. lecture du taux de change) ;
3. pour chaque entité x péril : `load()` lit et vérifie les fichiers, puis le dossier de sortie est créé (ou remplacé), puis `process()` écrit les fichiers traités.

Chaque processing ne redéfinit que ce qui lui est propre :

| Classe | Redéfinit |
|---|---|
| `Reformat` | `make_job()` (une règle doit exister pour le péril), `process()` |
| `LossAdjustment` | `process()` : multiplie les pertes par `self.factor`, nomme les sorties avec `self.output_name()` |
| `FxConversion` | `prepare()` (lit le taux dans le MCET), `output_name()` (remplace la devise) |
| `Rescale` | `prepare()` (facteur = `rate`) |
| `SubperilAggregation` | `iter_targets()`, `make_job()` (groupes, pools, devise), `load()`, `process()` |
| `FranceCyberMerge` | `prepare()` (taux), `load()` (calcul + vérification), `process()` |

Pour ajouter un processing : créer une classe qui hérite de `BaseProcessing`, l'ajouter à `PROCESSINGS` dans `pipeline.py` et à `PARAMS` dans `main.py`.

## Différences avec les scripts R

- Les fichiers d'origine ne sont jamais modifiés : tout est écrit dans un `OUTPUT_FOLDER` séparé.
- Un seul dossier d'input pour tous les processings, avec la structure de py_aggregation_cat.
- fx : la devise est remplacée uniquement dans le nom du fichier, pas dans tout le chemin.
- reformat : la colonne de perte unique s'appelle `AggregatedSTECLoBs` (au lieu de `AggregatedLobs` pour NU).
- aggregation : liste de sous-périls quelconque, plusieurs groupes par entité, sous-périls avec ou sans pool file, devise par entité ; les EVENTID des catfiles sont aussi décalés (désactivable).
