import pandas as pd
from src.cleaner import clean_df
from src.agent import parse_plan


def test_clean_df():
    df = pd.DataFrame({"a": [1, 1, 2, None], "b": ["x", "x", " y ", None], "vide": [None] * 4})
    out, rap = clean_df(df)
    assert "vide" in rap["colonnes_supprimees"]
    assert rap["doublons_supprimes"] == 1
    assert out.isna().sum().sum() == 0
    assert "y" in out["b"].tolist()


def test_inconnu_devient_manquant_puis_impute():
    df = pd.DataFrame({"op": ["A", "inconnu", "B", "A"], "n": [1, 2, 3, 4]})
    out, rap = clean_df(df)
    assert rap["valeurs_inconnues_normalisees"] == 1
    assert "inconnu" not in out["op"].tolist()


def test_plan_valide():
    p = parse_plan('{"steps":[{"op":"diagnose"},{"op":"query","question":"x"}]}', "req")
    assert [s["op"] for s in p] == ["diagnose", "query"]


def test_plan_de_secours():
    assert parse_plan("n'importe quoi", "ma demande")[2]["question"] == "ma demande"


def test_plan_operation_inconnue():
    assert parse_plan('{"steps":[{"op":"hack"},{"op":"clean"}]}', "r") == [{"op": "clean"}]
    

def test_identifiants_pas_pris_pour_des_dates():
    df = pd.DataFrame({"store_id": ["ST-30", "ST-1", "ST-72"] * 3,
                       "jour": ["2024-05-03", "2024-05-04", "2024-05-05"] * 3, "n": range(9)})
    out, rap = clean_df(df)
    assert rap["dates_converties"] == ["jour"]
    assert out["store_id"].tolist()[0] == "ST-30"