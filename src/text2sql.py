import re

from src.llm import chat

FENCE = "`" * 3   # évite d'écrire trois backticks littéraux dans le code

SYSTEM = f"""Tu es un expert SQL DuckDB. Tu traduis des questions en français en UNE requête SQL.
Règles strictes :
- Utilise uniquement la table data et uniquement les colonnes listées dans le schéma, recopiées exactement.
- Une seule requête SELECT. Jamais INSERT, UPDATE, DELETE, DROP, CREATE, ATTACH, COPY.
- Pour comparer du texte, utilise ILIKE '%mot%' plutôt que =.
- Si une colonne de date est de type texte (varchar), utilise TRY_CAST(colonne AS DATE).
- Pour extraire l'année d'une date : EXTRACT(year FROM colonne) AS annee.
- Pour un classement ou un top N, utilise ORDER BY ... DESC LIMIT N.
- Donne des alias lisibles aux colonnes calculées (ex. COUNT(*) AS nombre).
- Si la question est ambiguë, choisis l'interprétation la plus simple.
- Réponds uniquement avec la requête dans un bloc {FENCE}sql, sans explication.

Exemples :
Question : Combien de lignes y a-t-il ?
{FENCE}sql
SELECT COUNT(*) AS nombre_lignes FROM data
{FENCE}
Question : Quelles sont les 5 villes les plus fréquentes ?
{FENCE}sql
SELECT ville, COUNT(*) AS nombre FROM data GROUP BY ville ORDER BY nombre DESC LIMIT 5
{FENCE}
Question : Combien de lignes par année ?
{FENCE}sql
SELECT EXTRACT(year FROM date_creation) AS annee, COUNT(*) AS nombre FROM data WHERE date_creation IS NOT NULL GROUP BY annee ORDER BY annee
{FENCE}
"""

# Indices ajoutés SEULEMENT si le schéma contient la colonne indiquée (utile pour IRVE, sans casser les autres jeux).
HINTS = {
    "id_station_itinerance": (
        "Particularité : une ligne = un point de charge. Pour compter des STATIONS, utilise "
        "COUNT(DISTINCT id_station_itinerance). Pour compter des points de charge, utilise COUNT(*). "
        "Ne fais jamais SUM(nbre_pdc)."),
    "puissance_nominale": "La puissance est en kW (colonne puissance_nominale).",
}


def build_system(schema: str) -> str:
    extra = [h for col, h in HINTS.items() if f"- {col} (" in schema]
    return SYSTEM + ("\n" + "\n".join(extra) + "\n" if extra else "")


def extract_sql(text: str) -> str:
    """Extrait le SQL du bloc de code renvoyé par le modèle (ou le texte brut sinon)."""
    m = re.search(r"`{3}(?:sql)?\s*(.*?)`{3}", text, re.DOTALL | re.IGNORECASE)
    return (m.group(1) if m else text).strip().rstrip(";")


def generate_sql(question: str, schema: str, error: str = "", previous_sql: str = "") -> str:
    user = f"Schéma :\n{schema}\n\nQuestion : {question}"
    if error:   # auto-correction : on renvoie l'erreur au modèle
        user += (f"\n\nTa requête précédente a échoué.\nRequête :\n{previous_sql}\n"
                 f"Erreur :\n{error}\nCorrige-la.")
    out = chat([{"role": "system", "content": build_system(schema)},
                {"role": "user", "content": user}])
    return extract_sql(out)