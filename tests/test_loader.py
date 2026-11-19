import pandas as pd
from src.loader import clean_name, load_file, schema_text


def test_clean_name():
    assert clean_name("Puissance Nominale (kW)") == "puissance_nominale_kw"
    assert clean_name("Département") == "departement"
    assert clean_name("2024") == "c_2024"


def test_csv_point_virgule(tmp_path):
    f = tmp_path / "t.csv"
    f.write_text("Ville;Nb Habitants\nTunis;10\nSfax;5\n", encoding="utf-8")
    df = load_file(str(f), "t.csv")
    assert list(df.columns) == ["ville", "nb_habitants"]
    assert len(df) == 2
    assert "ville" in schema_text(df)


def test_irve_like(tmp_path):
    f = tmp_path / "i.csv"
    f.write_text("code_insee_commune;gratuit;date_mise_en_service;puissance_nominale\n"
                 "01001;true;2021-05-03;22\n2A004;false;2022-01-10;50\n", encoding="utf-8")
    df = load_file(str(f), "i.csv")
    assert df["code_insee_commune"].tolist() == ["01001", "2A004"]
    assert pd.api.types.is_bool_dtype(df["gratuit"])
    assert pd.api.types.is_datetime64_any_dtype(df["date_mise_en_service"])

def test_sqlite_plus_grosse_table(tmp_path):
    import sqlite3
    f = tmp_path / "b.db"
    con = sqlite3.connect(f)
    con.execute("CREATE TABLE petite (a INT)")
    con.execute("CREATE TABLE Grosse (Ville TEXT, N INT)")
    con.executemany("INSERT INTO Grosse VALUES (?, ?)", [("Tunis", 1), ("Sfax", 2), ("Gabes", 3)])
    con.execute("INSERT INTO petite VALUES (1)")
    con.commit(); con.close()
    df = load_file(str(f), "b.db")
    assert list(df.columns) == ["ville", "n"] and len(df) == 3
    

def test_json_avec_listes_dans_les_cellules(tmp_path):
    import json
    f = tmp_path / "d.json"
    f.write_text(json.dumps({"marches": {"marche": [
        {"id": "1", "titulaires": [{"id": "a"}], "montant": 10},
        {"id": "2", "titulaires": [{"id": "b"}, {"id": "c"}], "montant": 20}]}}), encoding="utf-8")
    df = load_file(str(f), "d.json")
    assert len(df) == 2
    assert isinstance(df["titulaires"].iloc[0], str)
    assert "titulaires" in schema_text(df)