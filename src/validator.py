import re
import sqlglot
from sqlglot import exp


class SQLValidationError(Exception):
    pass


# Mots interdits même dans un SELECT (lecture de fichiers, extensions, etc.)
BLOCKED = re.compile(
    r"\b(insert|update|delete|drop|create|alter|attach|detach|copy|pragma|install|load|"
    r"export|import|call|set|read_\w+|glob|getenv|httpfs)\b", re.IGNORECASE)


def validate_sql(sql: str, allowed_tables: set[str]) -> str:
    sql = (sql or "").strip().rstrip(";")
    if not sql:
        raise SQLValidationError("Requête vide.")
    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except sqlglot.errors.SqlglotError as e:   # ParseError et TokenError
        raise SQLValidationError(f"SQL invalide : {e}")
    if len(statements) != 1 or statements[0] is None:
        raise SQLValidationError("Une seule requête est autorisée.")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise SQLValidationError("Seules les requêtes SELECT sont autorisées.")
    if BLOCKED.search(re.sub(r"'(?:[^']|'')*'", "''", sql)):   # on ignore le contenu des textes entre guillemets
        raise SQLValidationError("Mot-clé interdit détecté.")
    allowed = {a.lower() for a in allowed_tables}
    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for t in tree.find_all(exp.Table):
        name = t.name.lower()
        if name and name not in allowed and name not in ctes:
            raise SQLValidationError(f"Table non autorisée : {name}")
    return sql