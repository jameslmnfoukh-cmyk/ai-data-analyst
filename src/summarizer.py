from src.llm import chat


def summarize(question: str, sql: str, df) -> str:
    if df is None or df.empty:
        return "La requête ne retourne aucun résultat."
    table = df.head(20).to_csv(index=False)
    prompt = (
        f"Question de l'utilisateur : {question}\n\n"
        f"Résultat ({len(df)} lignes, aperçu des 20 premières) :\n{table}\n\n"
        "Réponds en français en 2 ou 3 phrases : donne la réponse directe à la question, "
        "puis un fait marquant. Utilise uniquement les chiffres ci-dessus, n'invente rien.")
    return chat([{"role": "user", "content": prompt}], temperature=0.2).strip()