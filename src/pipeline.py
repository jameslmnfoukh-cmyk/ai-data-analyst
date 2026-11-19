from dataclasses import dataclass

import pandas as pd

from src.charts import auto_chart
from src.summarizer import summarize
from src.text2sql import generate_sql
from src.validator import SQLValidationError, validate_sql


@dataclass
class Result:
    question: str
    sql: str = ""
    df: pd.DataFrame | None = None
    fig: object = None
    summary: str = ""
    error: str = ""
    attempts: int = 1


def ask(question: str, con, schema: str, allowed=frozenset({"data"}),
        max_rows: int = 1000, max_attempts: int = 2) -> Result:
    res = Result(question)
    error, previous = "", ""
    for attempt in range(1, max_attempts + 1):
        res.attempts = attempt
        try:
            res.sql = generate_sql(question, schema, error, previous)
            res.sql = validate_sql(res.sql, set(allowed))
            res.df = con.execute(f"SELECT * FROM ({res.sql}) LIMIT {max_rows}").df()
            res.error = ""
            break
        except SQLValidationError as e:        # requête dangereuse : on ne réessaie pas
            res.error = f"Requête refusée par le contrôle de sécurité : {e}"
            return res
        except Exception as e:                 # erreur SQL : on renvoie l'erreur au modèle
            error, previous = str(e), res.sql
            res.error = f"Erreur d'exécution : {e}"
    if res.error:
        return res
    try:
        res.fig = auto_chart(res.df)
        res.summary = summarize(question, res.sql, res.df)
    except Exception as e:
        res.summary = f"(Synthèse indisponible : {e})"
    return res