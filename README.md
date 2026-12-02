# py_processing

Python code that performs all the processing for the MM process.

Retraitements des catfiles Man-Made. Remplace les scripts R `Reformat_*_files.R`, `from_USD_to_MXN.R`,
`UK_Exposure_Rescale.R` et `subperil_aggregator.R`.

Un lancement = **un processing**, appliqué à une liste **entité → périls**. Le dossier d'input n'est jamais
modifié. Les fichiers retraités sont écrits dans un dossier de sortie séparé, avec la même arborescence,
uniquement pour les entités et les périls traités.

| `PROCESSING` | Ce qu'il fait | Paramètres |
|---|---|---|
| `reformat_group` | Met les périls Group MM (NU, LB, CB…) au format `YEAR, EVENTID, <LoB>…`. S'il n'y a qu'une LoB, sa colonne s'appelle `AggregatedSTECLoBs`. | aucun (règles dans `config.REFORMAT_RULES`) |
| `fx` | Multiplie toutes les pertes (catfiles et pool files) par le taux du MCET. La devise est remplacée dans le nom des fichiers. | `from`, `to`, `mcet` (chemin du fichier, renseigné via `MCET_PATH`) ou `rate` |
| `rescale` | Multiplie toutes les pertes par un facteur. | `factor` |
| `merge` | Agrège des sous-périls en un péril, en décalant les EVENTID. Plusieurs groupes possibles par entité. | `pool_name`, optionnels `currency`, `eventid_offset` (les groupes se donnent dans `TARGETS`) |

---

## Utilisation

1. `pip install -r requirements.txt` (`main.py` installe aussi pandas et openpyxl s'ils manquent).
2. Dans [main.py](main.py), renseigne `INPUT_ROOT`, `OUTPUT_ROOT`, `MCET_PATH` (pour fx), `PROCESSING`, `TARGETS` et les `PARAMS` du processing choisi.
3. Lance d'abord en simulation (`DRY_RUN = True`) pour vérifier les fichiers concernés, puis `python main.py`.

```python
INPUT_ROOT  = Path(".../2. processing/20261016")                   # catfiles d'origine (jamais modifiés)
OUTPUT_ROOT = Path(".../3. final catfiles")                        # dossier parent des résultats
MCET_PATH   = Path(".../Market Consistent Economic Targets.xlsx")  # seulement pour fx

PROCESSING = "fx"      # "reformat_group" | "fx" | "rescale" | "merge"
TARGETS    = {...}     # quoi traiter (voir ci-dessous)
PARAMS     = {...}     # seuls ceux du processing choisi sont lus

DRY_RUN   = True       # simulation : affiche tout, n'écrit rien
OVERWRITE = False      # True : remplace un dossier entité/péril déjà présent dans la sortie
```

Exemples de `TARGETS` :

```python
PROCESSING = "fx";             TARGETS = {"MEX": ["CF"], "FRA": ["TE"]}
PROCESSING = "rescale";        TARGETS = {"UK": ["TE"]}
PROCESSING = "reformat_group"; TARGETS = {"DEU": ["NU", "LB", "CB"]}
PROCESSING = "merge";          TARGETS = {"MEX": {"CF": ["GL", "IND"], "YY": ["A", "B"]},
                                          "BEL": {"CF": ["GL", "IND", "XX"]}}
```

Pour `merge`, la forme est `entité → {péril fusionné: [sous-périls]}`.

### Enchaîner des processings

Le résultat d'un processing sert d'input au suivant. Exemple : conversion de MEX puis agrégation.

1. `fx` : `INPUT_ROOT = .../2. processing/20261016`, `OUTPUT_ROOT = .../processed` → résultats dans `.../processed/fx_20261202/`
2. `merge` : `INPUT_ROOT = .../processed/fx_20261202`, `OUTPUT_ROOT = .../processed` → résultats dans `.../processed/merge_20261202/`

Le dossier de sortie ne doit pas se trouver à l'intérieur de `INPUT_ROOT`.

---

## Arborescence attendue

```
<INPUT_ROOT>/
├── MEX/                              # entité
│   ├── GL/                           # péril : catfiles directement dans le dossier
│   │   ├── xxx_USD.csv                   # catfile
│   │   └── xxx_USD_pool_property.csv     # pool file (optionnel)
│   └── IND/ ...
└── FRA/
    ├── CB/                           # plusieurs catfiles possibles dans un péril
    │   ├── xxx_part1.csv
    │   └── xxx_part2.csv
    └── TE/                           # péril avec segments / runs (fx, rescale, reformat)
        ├── RL/run1/...
        └── RM/run1/...
```

- **Entités** : les dossiers placés directement sous `INPUT_ROOT`. **Périls** : les dossiers placés directement sous chaque entité.
- **Catfile** : `.csv` avec `YEAR`, `EVENTID` (casse indifférente), puis une colonne de perte par LoB. Le séparateur `,` ou `;` est détecté automatiquement. Avec `;`, la décimale `,` est acceptée.
- **Pool file** : fichier dont le nom contient `pool_property` (`YEAR`, `EVENTID`, `LOSS`).
- Les fichiers qui ne sont pas des `.csv` sont ignorés et signalés dans le journal.

| Processing | Segments / runs (sous-dossiers) | Particularités |
|---|---|---|
| `fx`, `rescale` | ✅ parcourus et reproduits dans la sortie | Pour fx, le nom doit contenir la devise sous la forme `_USD_` pour être renommé. Sinon, le nom est conservé. |
| `reformat_group` | ✅ | Fichiers au format brut Group MM. Le péril doit avoir une règle dans `config.py` (aujourd'hui NU, LB et CB). |
| `merge` | ❌ fichiers directement dans le dossier du sous-péril | Si un sous-péril a un pool file, tous doivent en avoir un. |

---

## Dossier de sortie

Les résultats sont écrits dans **`<OUTPUT_ROOT>/<processing>_<YYYYMMDD>/`**, avec la date du jour du lancement.
Par exemple, `o_processing/fx_20261202/MEX/GL/...`. Ce dossier contient aussi `processing_log.csv`.
Deux lancements du même processing le même jour écrivent dans le même dossier. Un même `<entité>/<péril>` y est alors refusé, sauf avec `OVERWRITE = True`.

| Processing | Fichiers produits |
|---|---|
| `fx` | Mêmes fichiers, pertes converties, `_USD_` → `_MXN_` dans le nom |
| `rescale` | Mêmes fichiers et mêmes noms, pertes × facteur |
| `reformat_group` | Mêmes noms, colonnes `YEAR, EVENTID, <LoB>…` (`AggregatedSTECLoBs` s'il n'y a qu'une LoB). Les pool files sont copiés tels quels. |
| `merge` | `<entité>/<péril fusionné>/` : catfiles de chaque sous-péril avec le suffixe `_GL`, `_IND`…, et un pool file unique nommé selon `pool_name`. Les dossiers des sous-périls sont supprimés de la sortie. |

---

## Détail des processings

### fx
- MCET = fichier indiqué par `MCET_PATH` dans `main.py` (chemin complet du `.xlsx`).
- Taux = onglet `FX rates` du MCET, en-tête en ligne 7, **ligne = devise de départ, colonne = devise d'arrivée** (même lecture que `mcet_df[base, target]` en R). Le taux utilisé est affiché.
- `_USD_` → `_MXN_` est remplacé seulement dans le **nom du fichier**, et seulement en tant que mot. Si la devise est absente du nom, le nom est conservé et c'est signalé.

### merge
- `TARGETS = {"MEX": {"CF": ["GL", "IND"], "YY": ["A", "B"]}}` donne `<sortie>/MEX/CF/` et `<sortie>/MEX/YY/` en un seul lancement. Chaque groupe est traité indépendamment, avec son propre décalage des EVENTID.
- Un sous-péril ne peut appartenir qu'à un seul groupe, et un péril fusionné ne peut pas être un sous-péril d'un autre groupe.
- **EVENTID** (dans chaque groupe) : le 1er sous-péril garde ses EVENTID, le i-ème reçoit `+ i × décalage`. Le décalage est la plus petite puissance de 10 supérieure au plus grand EVENTID (ex. 1 000 000), ou `eventid_offset`. **Le décalage est appliqué aux catfiles ET aux pool files**, pour que leurs EVENTID correspondent.
- Les catfiles sont copiés avec le suffixe du sous-péril : `<nom>_GL.csv`, `<nom>_IND.csv`.
- Les pool files sont concaténés et triés par `YEAR, EVENTID` dans un seul fichier nommé selon `pool_name` (par défaut `f2_MM_{entity}_{entity}_{target}_{target}_000000_{currency}_pool_property.csv`). `{currency}` est lue dans le nom des fichiers sources (ou forcée avec `currency`).
- Arrêt si un sous-péril a un pool file et un autre non (le pool serait incomplet), ou si un sous-péril contient des sous-dossiers.
- Les dossiers des sous-périls déjà présents dans le dossier de sortie sont supprimés.

### reformat_group
- Renommages communs : `Year`/`Trial` → `YEAR`, `Event ID`/`EventID` → `EVENTID`.
- Par péril (`config.REFORMAT_RULES`) : colonnes descriptives à supprimer (`SD` pour NU ; `Model_ID`, `origine`, `CountryNaceCode`, `Sectorial_*`, `Serial_Sector` pour LB). Pour un nouveau péril, ajoute une entrée dans ce dictionnaire.
- Toutes les autres colonnes sont des pertes. Si l'une d'elles n'est pas numérique, l'erreur indique de l'ajouter à `drop`.
- Les pool files éventuels sont copiés tels quels.

---

## Sécurités et contrôles

- L'input n'est jamais modifié, et le dossier de sortie ne peut pas se trouver à l'intérieur de `INPUT_ROOT`.
- Les dossiers et les paramètres sont vérifiés **avant** tout traitement (dossiers, MCET, groupes du merge).
- Si `<sortie>/<entité>/<péril>` existe déjà, le script s'arrête. Avec `OVERWRITE = True`, le dossier est remplacé.
- `DRY_RUN = True` : tout est calculé et affiché, rien n'est écrit.
- Journal `processing_log.csv` dans le dossier de sortie (complété à chaque lancement). Pour chaque fichier, il donne : lignes avant/après, perte totale avant/après/attendue, statut (`OK`, `KO`, `COPIE`, `IGNORE`, `SUPPR`). Pour `merge`, il contrôle aussi qu'aucun EVENTID n'est commun à deux sous-périls.

---

## Structure

```
py_processing/
├── main.py                    # paramètres et lancement
├── processing/
│   ├── config.py              # constantes, règles de reformat, nom par défaut du pool fusionné
│   ├── io.py                  # lecture / écriture des csv, repérage des colonnes
│   ├── context.py             # dossiers, dry run, overwrite, journal et contrôles
│   ├── pipeline.py            # choix du processing, vérifications, exécution
│   └── ops/
│       ├── scale.py           # fx et rescale (même moteur : multiplication par un facteur)
│       ├── merge.py           # agrégation de sous-périls
│       └── reformat.py        # Group MM -> format Local MM
└── tests/
    ├── data/                  # données de test, vide par défaut (voir section Tests)
    └── test_processing.py     # tests automatiques
```

---

## Tests

`tests/test_processing.py` contient 16 tests automatiques qui vérifient les 4 processings et les sécurités
(dry run, overwrite, erreurs de paramètres). Ils ne sont pas utilisés par `main.py`. Lance-les après une
modification du code pour vérifier que rien n'est cassé.

Chaque test travaille sur une copie temporaire de `tests/data/` : les fichiers de ce dossier ne sont jamais
modifiés. **Si `tests/data/` est vide ou absent, les tests sont ignorés** (`1 skipped`).

### Lancer les tests

1. Remplis `tests/data/` avec les fichiers ci-dessous.
2. Installe pytest (une seule fois) : `pip install pytest`.
3. Depuis le dossier `py_processing`, lance `python -m pytest tests`. Résultat attendu : `16 passed`.

Pour ne pas publier ces données sur GitHub, ajoute `tests/data/*` dans `.gitignore`.

### Contenu attendu de `tests/data/`

Les tests vérifient des valeurs exactes (taux de 18, décalage de 1 000, ordre des EVENTID...).
Les fichiers doivent donc reprendre **exactement** ce contenu.

```
tests/data/
├── DEU/
│   ├── NU/f2_MM_DEU_DEU_NU_NU_000000_EUR.csv
│   ├── LB/f2_MM_DEU_DEU_LB_LB_000000_EUR.csv
│   └── CB/f2_MM_DEU_DEU_CB_CB_000000_EUR_first_part.csv
│          f2_MM_DEU_DEU_CB_CB_000000_EUR_third_part.csv
├── MEX/
│   ├── GL/f2_MM_MEX_MEX_GL_GL_000000_USD.csv  + f2_MM_MEX_MEX_GL_GL_000000_USD_pool_property.csv
│   ├── IND/f2_MM_MEX_MEX_IND_IND_000000_USD.csv + f2_MM_MEX_MEX_IND_IND_000000_USD_pool_property.csv
│   ├── XX/f2_MM_MEX_MEX_XX_XX_000000_USD.csv  + f2_MM_MEX_MEX_XX_XX_000000_USD_pool_property.csv
│   ├── A/MEX_A_EUR.csv
│   ├── B/MEX_B_EUR.csv
│   └── Market Consistent Economic Targets - test.xlsx
└── UK/
    └── TE/f2_MM_UK_UK_TE_TE_000000_GBP.csv + f2_MM_UK_UK_TE_TE_000000_GBP_pool_property.csv
```

**DEU : format brut Group MM** (pour `reformat_group`)

`DEU/NU/f2_MM_DEU_DEU_NU_NU_000000_EUR.csv`
```
Trial,EventID,Mean,SD
12,501,1000.5,300.15
12,502,0.0,0.0
4870,503,250.25,75.0
49999,504,12.75,3.8
```

`DEU/LB/f2_MM_DEU_DEU_LB_LB_000000_EUR.csv`
```
Year,Event ID,Model_ID,origine,CountryNaceCode,Sectorial_Sector,Serial_Sector,Sectorial_Cover,LIABILITY,PROPERTY
3,701,7,DEU,DE_K64,Finance,S1,D&O,68871.45,0.0
3,702,3,EXT,DE_C10,Construction,S2,PL,405.03,12.5
150,703,12,DEU,DE_F41,Food,S1,GL,0.0,0.0
27000,704,1,DEU,DE_K64,Finance,S2,GL,1500.0,800.25
```

`DEU/CB/f2_MM_DEU_DEU_CB_CB_000000_EUR_first_part.csv` (séparateur `;`, décimale `,`)
```
Year;Event ID;PROPERTY;BI
5;801;5312,03;1458,93
5;802;0,0;22,72
900;803;32638,76;0,0
```

`DEU/CB/f2_MM_DEU_DEU_CB_CB_000000_EUR_third_part.csv`
```
Year;Event ID;LIABILITY
7;901;1200,5
42;902;0,0
```

**MEX : catfiles en USD** (pour `fx` et `merge`). GL et IND ont volontairement les EVENTID 101 et 102 en commun.

`MEX/GL/f2_MM_MEX_MEX_GL_GL_000000_USD.csv`
```
YEAR,EVENTID,PROPERTY,LIABILITY
1,101,100.0,50.0
1,102,0.0,20.0
2,103,300.0,0.0
5,250,10.5,4.5
```

`MEX/GL/f2_MM_MEX_MEX_GL_GL_000000_USD_pool_property.csv`
```
YEAR,EVENTID,LOSS
1,101,151.5
1,102,20.2
2,103,303.0
5,250,15.15
```

`MEX/IND/f2_MM_MEX_MEX_IND_IND_000000_USD.csv`
```
YEAR,EVENTID,PROPERTY,LIABILITY
1,101,1000.0,0.0
3,102,200.0,25.0
3,300,0.0,75.0
4,999,40.0,10.0
```

`MEX/IND/f2_MM_MEX_MEX_IND_IND_000000_USD_pool_property.csv`
```
YEAR,EVENTID,LOSS
1,101,1010.0
3,102,227.25
3,300,75.75
4,999,50.5
```

`MEX/XX/f2_MM_MEX_MEX_XX_XX_000000_USD.csv`
```
YEAR,EVENTID,PROPERTY
1,5,1.0
```

`MEX/XX/f2_MM_MEX_MEX_XX_XX_000000_USD_pool_property.csv` (colonne `Loss` en minuscules, volontairement)
```
YEAR,EVENTID,Loss
1,5,1.0
```

`MEX/A/MEX_A_EUR.csv`
```
YEAR,EVENTID,PROPERTY
1,1,1.0
2,2,2.0
```

`MEX/B/MEX_B_EUR.csv`
```
YEAR,EVENTID,PROPERTY
1,1,1.0
2,3,2.0
```

`MEX/Market Consistent Economic Targets - test.xlsx` : un classeur Excel avec un onglet **`FX rates`** :
- en-tête des devises en **ligne 7**, à partir de la colonne B : `Currency`, `EUR`, `USD`, `MXN`, `GBP` ;
- à partir de la ligne 8 : une ligne par devise de départ (`EUR`, `USD`, `MXN`, `GBP`) avec ses taux vers chaque devise d'arrivée ;
- **le taux ligne `USD` / colonne `MXN` doit valoir 18**. Les autres taux ne sont pas vérifiés ;
- la devise `XYZ` ne doit pas y figurer (un test vérifie qu'elle est refusée).

**UK : catfile en GBP** (pour `rescale`)

`UK/TE/f2_MM_UK_UK_TE_TE_000000_GBP.csv`
```
YEAR,EVENTID,PROPERTY,BI
8,1001,3477.01,28297.69
8,1002,0.0,47563.16
310,1003,1250.0,0.0
```

`UK/TE/f2_MM_UK_UK_TE_TE_000000_GBP_pool_property.csv`
```
YEAR,EVENTID,LOSS
8,1001,32092.45
8,1002,48038.79
310,1003,1262.5
```
