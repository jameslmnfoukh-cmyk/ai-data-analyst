import asyncio
import json
import re
from dataclasses import dataclass, field

import pandas as pd
import plotly.io as pio
from fastmcp import Client

from src.llm import chat
from src.mcp_server import mcp
from src.text2sql import generate_sql

MAX_RETRIES = 3
ALLOWED_OPS = {"diagnose", "clean", "query", "chart"}

PLAN_SYSTEM = """Tu es un agent d'analyse de données. D'après la demande de l'utilisateur et le schéma,
tu choisis les opérations à enchaîner.
Opérations disponibles :
- diagnose : diagnostic de qualité (complétude, doublons, anomalies)
- clean : nettoyage automatique (colonnes vides, doublons, valeurs manquantes)
- query : poser UNE question précise sur les données (champ "question")
- chart : tracer le graphique du dernier résultat de query
Réponds uniquement avec un JSON, sans texte autour, de la forme :
{"steps": [{"op": "diagnose"}, {"op": "clean"}, {"op": "query", "question": "..."}, {"op": "chart"}]}
Règles : 8 étapes maximum ; une étape chart suit toujours une étape query ;
décompose une demande globale en 2 à 4 questions précises."""


@dataclass
class AgentRun:
    plan: list = field(default_factory=list)
    journal: list = field(default_factory=list)   # [{op, status, detail, sql?, preview?}]
    tables: list = field(default_factory=list)    # [(titre, DataFrame)]
    figures: list = field(default_factory=list)   # [(titre, figure Plotly)]
    report: str = ""


def parse_plan(text: str, request: str) -> list:
    """Extrait le JSON du plan ; plan par défaut si le SLM s'est trompé."""
    try:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        steps = json.loads(m.group(0))["steps"]
        steps = [s for s in steps if isinstance(s, dict) and s.get("op") in ALLOWED_OPS]
        steps = [s for s in steps if s["op"] != "query" or s.get("question")][:8]
        if steps:
            return steps
    except Exception:
        pass
    return [{"op": "diagnose"}, {"op": "clean"},
            {"op": "query", "question": request}, {"op": "chart"}]


async def _call(client, tool: str, args: dict | None = None) -> dict:
    res = await client.call_tool(tool, args or {})
    content = getattr(res, "content", res)
    return json.loads(content[0].text)


async def run_agent_async(request: str, path: str, on_event=None) -> AgentRun:
    run = AgentRun()

    def log(op, status, detail, **extra):
        ev = {"op": op, "status": status, "detail": detail, **extra}
        run.journal.append(ev)
        if on_event:
            on_event(ev)

    async with Client(mcp) as client:
        # --- Chargement ---
        info = await _call(client, "load_dataset", {"path": path})
        if "error" in info:
            log("load", "error", info["error"])
            run.report = f"Impossible de charger le fichier : {info['error']}"
            return run
        log("load", "ok", f"{info['lignes']} lignes, {info['colonnes']} colonnes")
        schema = (await _call(client, "get_schema"))["schema"]

        # --- Planification par le SLM ---
        try:
            raw = chat([{"role": "system", "content": PLAN_SYSTEM},
                        {"role": "user", "content": f"Schéma :\n{schema}\n\nDemande : {request}"}])
        except Exception as e:                     # modèle indisponible : plan par défaut
            raw = ""
            log("plan", "retry", f"Planification impossible ({e}), plan par défaut")
        run.plan = parse_plan(raw, request)
        log("plan", "ok", " → ".join(s["op"] for s in run.plan))

        # --- Exécution étape par étape ---
        last_ok = False
        for step in run.plan:
            op = step["op"]

            if op == "diagnose":
                p = await _call(client, "profile_data")
                log("diagnose", "ok",
                    f"{p['lignes']} lignes, {p['doublons']} doublons, {p['manquants_total']} valeurs manquantes, "
                    f"colonnes très vides : {p['colonnes_tres_vides']}, colonnes avec outliers : {p['colonnes_avec_outliers']}")

            elif op == "clean":
                r = await _call(client, "clean_data")
                log("clean", "ok",
                    f"{r['doublons_supprimes']} doublons supprimés, colonnes supprimées : {r['colonnes_supprimees']}, "
                    f"valeurs « inconnu » normalisées : {r['valeurs_inconnues_normalisees']}, "
                    f"imputations : {r['valeurs_imputees']}, dates converties : {r['dates_converties']}")
                schema = (await _call(client, "get_schema"))["schema"]   # le schéma a pu changer

            elif op == "query":
                question, prev, err, last_ok = step["question"], "", "", False
                for attempt in range(1, MAX_RETRIES + 1):
                    try:
                        sql = generate_sql(question, schema, error=err, previous_sql=prev)
                    except Exception as e:
                        log("query", "error", f"Modèle indisponible : {e}")
                        break
                    res = await _call(client, "run_sql", {"sql": sql})
                    if "error" not in res:
                        df = pd.DataFrame(res["rows"])
                        run.tables.append((question, df))
                        log("query", "ok", f"{question} → {res['n_rows']} lignes (essai {attempt})",
                            sql=res["sql"], preview=df.head(5).to_csv(index=False))
                        last_ok = True
                        break
                    log("query", "retry", f"Essai {attempt} échoué : {res['error']}", sql=sql)
                    prev, err = sql, res["error"]
                else:
                    log("query", "error", f"Abandon après {MAX_RETRIES} essais : {question}")

            elif op == "chart":
                if not last_ok:
                    log("chart", "skipped", "Pas de résultat à représenter.")
                    continue
                res = await _call(client, "make_chart")
                if "figure" in res:
                    fig = pio.from_json(json.dumps(res["figure"]))
                    run.figures.append((run.tables[-1][0], fig))
                    log("chart", "ok", "Graphique généré")
                else:
                    log("chart", "skipped", res.get("info") or res.get("error", ""))

    # --- Compte rendu final par le SLM ---
    faits = "\n".join(
        f"- [{e['op']}] {e['detail']}" + (f"\n  aperçu :\n{e['preview']}" if e.get("preview") else "")
        for e in run.journal if e["status"] in ("ok", "error"))
    try:
        run.report = chat([{"role": "user", "content":
            f"Demande : {request}\n\nOpérations effectuées et résultats :\n{faits}\n\n"
            "Rédige en français un compte rendu de 5 phrases maximum : ce qui a été fait, "
            "puis les principaux enseignements. Utilise uniquement les faits ci-dessus."}],
            temperature=0.2).strip()
    except Exception as e:
        run.report = f"(Compte rendu indisponible : {e})\n\n{faits}"
    return run


def run_agent(request: str, path: str, on_event=None) -> AgentRun:
    return asyncio.run(run_agent_async(request, path, on_event))


if __name__ == "__main__":
    import sys
    r = run_agent(sys.argv[2], sys.argv[1], on_event=lambda e: print(e["op"], e["status"], e["detail"]))
    print("\n", r.report)