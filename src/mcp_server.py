import json
import tempfile
from pathlib import Path

from fastmcp import FastMCP

from src.charts import auto_chart
from src.cleaner import clean_df
from src.loader import load_file, make_connection, schema_text
from src.profiler import profile_df
from src.validator import SQLValidationError, validate_sql

mcp = FastMCP("data-analyst")

# État du serveur : un seul dataset en mémoire (suffisant pour la démo)
STATE = {"df": None, "con": None, "last": None}

# Sécurité : on ne charge que depuis data/ ou le dossier temporaire
ALLOWED_DIRS = [Path("data").resolve(), Path(tempfile.gettempdir()).resolve()]


def _out(obj) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False)


def _no_data():
    return _out({"error": "Aucun dataset chargé. Appelle load_dataset d'abord."})


@mcp.tool()
def load_dataset(path: str) -> str:
    """Charge un fichier de données (csv, xlsx, parquet, json) et le rend interrogeable."""
    p = Path(path).resolve()
    if not any(d == p or d in p.parents for d in ALLOWED_DIRS):
        return _out({"error": "Chemin non autorisé."})
    try:
        df = load_file(str(p), p.name)
    except Exception as e:
        return _out({"error": f"Lecture impossible : {e}"})
    STATE.update(df=df, con=make_connection(df), last=None)
    return _out({"lignes": len(df), "colonnes": len(df.columns)})


@mcp.tool()
def get_schema() -> str:
    """Renvoie le schéma de la table data (colonnes, types, exemples)."""
    if STATE["df"] is None:
        return _no_data()
    return _out({"schema": schema_text(STATE["df"])})


@mcp.tool()
def profile_data() -> str:
    """Diagnostic de qualité : complétude, types, doublons, valeurs aberrantes."""
    if STATE["df"] is None:
        return _no_data()
    return _out(profile_df(STATE["df"]))


@mcp.tool()
def clean_data() -> str:
    """Nettoie le dataset : colonnes vides, doublons, dates, valeurs manquantes."""
    if STATE["df"] is None:
        return _no_data()
    df, rapport = clean_df(STATE["df"])
    STATE.update(df=df, con=make_connection(df))
    return _out(rapport)


@mcp.tool()
def run_sql(sql: str) -> str:
    """Exécute une requête SELECT DuckDB sur la table data après validation de sécurité."""
    if STATE["con"] is None:
        return _no_data()
    try:
        safe = validate_sql(sql, {"data"})
        df = STATE["con"].execute(f"SELECT * FROM ({safe}) LIMIT 1000").df()
    except SQLValidationError as e:
        return _out({"error": f"Requête refusée : {e}"})
    except Exception as e:
        return _out({"error": str(e)})
    STATE["last"] = df
    return _out({"sql": safe, "n_rows": len(df), "columns": list(df.columns),
                 "rows": df.head(200).to_dict("records")})


@mcp.tool()
def make_chart() -> str:
    """Trace le graphique le plus adapté au dernier résultat de run_sql."""
    if STATE["last"] is None:
        return _out({"error": "Aucun résultat à représenter."})
    fig = auto_chart(STATE["last"])
    if fig is None:
        return _out({"info": "Un tableau suffit pour ce résultat."})
    return _out({"figure": json.loads(fig.to_json())})


if __name__ == "__main__":
    mcp.run()   # mode stdio : utilisable par un client MCP externe