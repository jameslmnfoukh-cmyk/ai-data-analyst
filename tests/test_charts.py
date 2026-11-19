import pandas as pd
from src.charts import auto_chart


def test_pas_de_graphique_pour_une_ligne():
    assert auto_chart(pd.DataFrame({"n": [5]})) is None


def test_courbe_pour_une_serie_temporelle():
    fig = auto_chart(pd.DataFrame({"mois": ["2024-01", "2024-02"], "n": [1, 2]}))
    assert fig.data[0].type == "scatter"


def test_camembert_peu_de_categories():
    assert auto_chart(pd.DataFrame({"ville": ["a", "b", "c"], "n": [1, 2, 3]})).data[0].type == "pie"


def test_barres_beaucoup_de_categories():
    df = pd.DataFrame({"ville": list("abcdefgh"), "n": range(8)})
    assert auto_chart(df).data[0].type == "bar"