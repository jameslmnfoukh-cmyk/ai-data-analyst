import pandas as pd
from src import pipeline, text2sql
from src.loader import make_connection, schema_text

DF = pd.DataFrame({"ville": ["a", "b", "a"], "n": [1, 2, 3]})


def _run(monkeypatch, reponses, question="q"):
    it = iter(reponses)
    monkeypatch.setattr(text2sql, "chat", lambda m, temperature=0: next(it))
    monkeypatch.setattr(pipeline, "summarize", lambda q, s, d: "synthèse")
    return pipeline.ask(question, make_connection(DF), schema_text(DF))


def test_requete_correcte(monkeypatch):
    res = _run(monkeypatch, ["SELECT ville, COUNT(*) AS n FROM data GROUP BY ville"])
    assert res.error == "" and res.attempts == 1 and len(res.df) == 2


def test_auto_correction_colonne_inventee(monkeypatch):
    res = _run(monkeypatch, ["SELECT nope FROM data", "SELECT COUNT(*) AS n FROM data"])
    assert res.error == "" and res.attempts == 2


def test_requete_dangereuse_refusee(monkeypatch):
    res = _run(monkeypatch, ["DROP TABLE data"])
    assert "sécurité" in res.error and res.df is None