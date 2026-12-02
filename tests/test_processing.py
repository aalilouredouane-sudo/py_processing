import shutil
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from processing import ProcessingPipeline  # noqa: E402
from processing.config import SINGLE_LOB_NAME  # noqa: E402


# Données de test : tests/data/ doit contenir les fichiers décrits dans le README (section Tests).
# Si le dossier est absent ou vide, les tests sont ignorés.
DATA = Path(__file__).resolve().parent / "data"
if not DATA.is_dir() or not any(DATA.iterdir()):
    pytest.skip(f"données de test absentes : remplis {DATA} (voir README, section Tests)",
                allow_module_level=True)
MCET = "MEX/Market Consistent Economic Targets - test.xlsx"
USD_MXN = 18   # taux USD -> MXN du MCET de test


@pytest.fixture
def data(tmp_path):
    """Copie de tests/data : chaque test travaille sur sa propre copie."""
    return Path(shutil.copytree(DATA, tmp_path / "in"))


def snapshot(root: Path) -> dict:
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def run(data, base, processing, targets, params=None, **kw):
    return ProcessingPipeline(data, base, processing, targets, params or {}, **kw).run()


def outdir(tmp_path, processing):
    """Dossier de sortie réel : OUTPUT_ROOT/<processing>_<YYYYMMDD>."""
    return tmp_path / "out" / f"{processing}_{date.today():%Y%m%d}"


def test_fx_converts_renames_and_keeps_input(data, tmp_path):
    before = snapshot(data)
    out = outdir(tmp_path, "fx")
    rec = run(data, tmp_path / "out", "fx", {"MEX": ["GL"]}, {"from": "USD", "to": "MXN", "mcet": data / MCET})
    rate = USD_MXN

    src = pd.read_csv(data / "MEX/GL/f2_MM_MEX_MEX_GL_GL_000000_USD.csv")
    res = pd.read_csv(out / "MEX/GL/f2_MM_MEX_MEX_GL_GL_000000_MXN.csv")
    np.testing.assert_allclose(res[["PROPERTY", "LIABILITY"]], src[["PROPERTY", "LIABILITY"]] * rate)
    assert (res[["YEAR", "EVENTID"]] == src[["YEAR", "EVENTID"]]).all().all()
    pool = pd.read_csv(out / "MEX/GL/f2_MM_MEX_MEX_GL_GL_000000_MXN_pool_property.csv")
    np.testing.assert_allclose(pool["LOSS"],
                               pd.read_csv(data / "MEX/GL/f2_MM_MEX_MEX_GL_GL_000000_USD_pool_property.csv")["LOSS"] * rate)
    assert set(rec["status"]) == {"OK"}
    assert snapshot(data) == before                      # input intact
    assert not (out / "MEX/IND").exists()                # seuls les périls demandés sont écrits


def test_fx_mcet_must_be_a_file(data, tmp_path):
    with pytest.raises(FileNotFoundError, match="MCET introuvable"):
        run(data, tmp_path / "out", "fx", {"MEX": ["GL"]}, {"from": "USD", "to": "MXN", "mcet": data / "MEX"})


def test_fx_manual_rate(data, tmp_path):
    run(data, tmp_path / "out", "fx", {"MEX": ["IND"]}, {"from": "USD", "to": "MXN", "rate": 2})
    src = pd.read_csv(data / "MEX/IND/f2_MM_MEX_MEX_IND_IND_000000_USD.csv")
    res = pd.read_csv(outdir(tmp_path, "fx") / "MEX/IND/f2_MM_MEX_MEX_IND_IND_000000_MXN.csv")
    np.testing.assert_allclose(res["PROPERTY"], src["PROPERTY"] * 2)


def test_fx_unknown_currency(data, tmp_path):
    with pytest.raises(KeyError):
        run(data, tmp_path / "out", "fx", {"MEX": ["GL"]}, {"from": "XYZ", "to": "MXN", "mcet": data / MCET})


def test_rescale_keeps_names(data, tmp_path):
    out = outdir(tmp_path, "rescale")
    run(data, tmp_path / "out", "rescale", {"UK": ["TE"]}, {"factor": 0.2})
    src = pd.read_csv(data / "UK/TE/f2_MM_UK_UK_TE_TE_000000_GBP.csv")
    res = pd.read_csv(out / "UK/TE/f2_MM_UK_UK_TE_TE_000000_GBP.csv")
    np.testing.assert_allclose(res[["PROPERTY", "BI"]], src[["PROPERTY", "BI"]] * 0.2)


def test_merge_offsets_catfiles_and_pool_consistently(data, tmp_path):
    out = outdir(tmp_path, "merge")
    rec = run(data, tmp_path / "out", "merge", {"MEX": {"CF": ["GL", "IND"]}})
    cf = out / "MEX/CF"
    gl = pd.read_csv(cf / "f2_MM_MEX_MEX_GL_GL_000000_USD_GL.csv")
    ind = pd.read_csv(cf / "f2_MM_MEX_MEX_IND_IND_000000_USD_IND.csv")
    pool = pd.read_csv(cf / "f2_MM_MEX_MEX_CF_CF_000000_USD_pool_property.csv")
    ind_src = pd.read_csv(data / "MEX/IND/f2_MM_MEX_MEX_IND_IND_000000_USD.csv")
    gl_src = pd.read_csv(data / "MEX/GL/f2_MM_MEX_MEX_GL_GL_000000_USD.csv")
    assert set(gl_src["EVENTID"]) & set(ind_src["EVENTID"]) == {101, 102}  # collisions avant décalage

    assert (ind["EVENTID"] == ind_src["EVENTID"] + 1000).all()   # plus grand EVENTID = 999
    assert not set(gl["EVENTID"]) & set(ind["EVENTID"])
    # les EVENTID des catfiles et du pool fusionné correspondent
    assert set(pool["EVENTID"]) == set(gl["EVENTID"]) | set(ind["EVENTID"])
    assert len(pool) == len(gl) + len(ind)
    assert pool[["YEAR", "EVENTID"]].equals(pool[["YEAR", "EVENTID"]].sort_values(["YEAR", "EVENTID"]))
    assert set(rec["status"]) == {"OK"}
    assert sorted(p.name for p in out.joinpath("MEX").iterdir()) == ["CF"]
    assert list(pool["EVENTID"]) == [101, 102, 1101, 103, 1102, 1300, 1999, 250]


def test_merge_three_subperils_and_options(data, tmp_path):
    """IND, GL, XX (pool de XX avec une colonne 'Loss' en minuscules), décalage fixé à 1e8."""
    out = outdir(tmp_path, "merge")
    run(data, tmp_path / "out", "merge", {"MEX": {"ALL": ["IND", "GL", "XX"]}},
        {"eventid_offset": 10 ** 8, "pool_name": "{entity}_{target}_pool_property.csv"})
    pool = pd.read_csv(out / "MEX/ALL/MEX_ALL_pool_property.csv")
    assert 2 * 10 ** 8 + 5 in set(pool["EVENTID"])
    assert pool["EVENTID"].is_unique


def test_merge_missing_pool_in_one_subperil_fails(data, tmp_path):
    (data / "MEX/IND/f2_MM_MEX_MEX_IND_IND_000000_USD_pool_property.csv").unlink()
    with pytest.raises(ValueError, match="pool file"):
        run(data, tmp_path / "out", "merge", {"MEX": {"CF": ["GL", "IND"]}})


def test_merge_removes_subperil_folders_from_output(data, tmp_path):
    out = outdir(tmp_path, "merge")
    (out / "MEX/GL").mkdir(parents=True)
    run(data, tmp_path / "out", "merge", {"MEX": {"CF": ["GL", "IND"]}})
    assert not (out / "MEX/GL").exists()


def test_reformat_group(data, tmp_path):
    out = outdir(tmp_path, "reformat_group")
    rec = run(data, tmp_path / "out", "reformat_group", {"DEU": ["NU", "LB", "CB"]})
    nu = pd.read_csv(out / "DEU/NU/f2_MM_DEU_DEU_NU_NU_000000_EUR.csv")
    assert list(nu.columns) == ["YEAR", "EVENTID", SINGLE_LOB_NAME]
    lb = pd.read_csv(out / "DEU/LB/f2_MM_DEU_DEU_LB_LB_000000_EUR.csv")
    assert list(lb.columns) == ["YEAR", "EVENTID", "LIABILITY", "PROPERTY"]
    cb1 = pd.read_csv(out / "DEU/CB/f2_MM_DEU_DEU_CB_CB_000000_EUR_first_part.csv")
    cb3 = pd.read_csv(out / "DEU/CB/f2_MM_DEU_DEU_CB_CB_000000_EUR_third_part.csv")
    assert list(cb1.columns) == ["YEAR", "EVENTID", "PROPERTY", "BI"]
    assert list(cb3.columns) == ["YEAR", "EVENTID", SINGLE_LOB_NAME]
    raw = pd.read_csv(data / "DEU/CB/f2_MM_DEU_DEU_CB_CB_000000_EUR_first_part.csv", sep=";", decimal=",")
    np.testing.assert_allclose(cb1["PROPERTY"], raw["PROPERTY"])   # décimales "," bien lues
    assert set(rec["status"]) == {"OK"}


def test_reformat_unknown_peril(data, tmp_path):
    with pytest.raises(ValueError, match="pas de règle"):
        run(data, tmp_path / "out", "reformat_group", {"MEX": ["GL"]})


def test_dry_run_writes_nothing(data, tmp_path):
    out = outdir(tmp_path, "merge")
    run(data, tmp_path / "out", "merge", {"MEX": {"CF": ["GL", "IND"]}}, dry_run=True)
    assert not (tmp_path / "out").exists()


def test_existing_output_refused_then_overwritten(data, tmp_path):
    out = outdir(tmp_path, "rescale")
    run(data, tmp_path / "out", "rescale", {"UK": ["TE"]}, {"factor": 0.5})
    with pytest.raises(FileExistsError):
        run(data, tmp_path / "out", "rescale", {"UK": ["TE"]}, {"factor": 0.5})
    run(data, tmp_path / "out", "rescale", {"UK": ["TE"]}, {"factor": 0.5}, overwrite=True)
    log = pd.read_csv(out / "processing_log.csv")
    assert len(log) == 4  # 2 fichiers x 2 exécutions réussies


def test_validation_errors(data, tmp_path):
    with pytest.raises(ValueError, match="ne doit pas être dans input_root"):
        run(data, data, "rescale", {"UK": ["TE"]}, {"factor": 0.2})
    with pytest.raises(FileNotFoundError, match="FRA/XX"):
        run(data, tmp_path / "o", "rescale", {"FRA": ["XX"]}, {"factor": 0.2})
    with pytest.raises(ValueError, match="inconnu"):
        run(data, tmp_path / "o", "foo", {"UK": ["TE"]})
    with pytest.raises(ValueError, match="au moins 2"):
        run(data, tmp_path / "o", "merge", {"MEX": {"CF": ["GL"]}})
    with pytest.raises(ValueError, match="dictionnaire"):
        run(data, tmp_path / "o", "merge", {"MEX": ["GL", "IND"]})
    with pytest.raises(ValueError, match="ne se renseigne plus"):
        run(data, tmp_path / "o", "merge", {"MEX": {"CF": ["GL", "IND"]}}, {"target": "CF"})
    with pytest.raises(ValueError, match="utilisé dans"):
        run(data, tmp_path / "o", "merge", {"MEX": {"CF": ["GL", "IND"], "YY": ["GL", "XX"]}})
    with pytest.raises(ValueError, match="à la fois"):
        run(data, tmp_path / "o", "merge", {"MEX": {"CF": ["GL", "IND"], "YY": ["CF", "XX"]}})


def test_merge_several_groups_per_entity(data, tmp_path):
    """MEX : CF <- GL + IND et YY <- A + B, en un seul lancement."""
    out = outdir(tmp_path, "merge")
    rec = run(data, tmp_path / "out", "merge", {"MEX": {"CF": ["GL", "IND"], "YY": ["A", "B"]}})
    assert (out / "MEX/CF/f2_MM_MEX_MEX_CF_CF_000000_USD_pool_property.csv").exists()
    b = pd.read_csv(out / "MEX/YY/MEX_B_EUR_B.csv")
    assert list(b["EVENTID"]) == [11, 13]          # décalage propre au groupe YY (max 3 -> 10)
    assert not list((out / "MEX/YY").glob("*pool_property*"))   # pas de pool file dans A et B
    assert set(rec["status"]) == {"OK"}


def test_output_folder_named_with_processing_and_date(data, tmp_path):
    run(data, tmp_path / "out", "rescale", {"UK": ["TE"]}, {"factor": 0.5})
    expected = f"rescale_{date.today():%Y%m%d}"
    assert [p.name for p in (tmp_path / "out").iterdir()] == [expected]
    assert (tmp_path / "out" / expected / "UK/TE/f2_MM_UK_UK_TE_TE_000000_GBP.csv").exists()
    assert (tmp_path / "out" / expected / "processing_log.csv").exists()
