import re
import pandas as pd
import plotly.express as px

TIME_NAME = re.compile(r"(date|mois|month|annee|year|jour|day|periode|trimestre)", re.I)


def auto_chart(df: pd.DataFrame):
    """Renvoie une figure Plotly adaptée au résultat, ou None si un tableau suffit."""
    if df is None or df.empty or len(df) < 2:
        return None
    num = df.select_dtypes(include="number").columns.tolist()
    dt = df.select_dtypes(include="datetime").columns.tolist()
    other = [c for c in df.columns if c not in num and c not in dt]

    # 1. Série temporelle : colonne date, ou colonne nommée mois/année…
    time_col = (dt[0] if dt else
                next((c for c in df.columns if TIME_NAME.search(c)), None))
    values = [c for c in num if c != time_col]
    if time_col and values:
        d = df.sort_values(time_col)
        return px.line(d, x=time_col, y=values, markers=True, title="Évolution")

    # 2. Catégorie + nombre : barres triées (camembert si peu de parts)
    if other and num:
        cat, val = other[0], num[0]
        d = df.sort_values(val, ascending=False).head(25)
        if len(d) <= 6 and (d[val] >= 0).all():
            return px.pie(d, names=cat, values=val, title=f"{val} par {cat}")
        return px.bar(d, x=cat, y=val, title=f"{val} par {cat}")

    # 3. Deux nombres : nuage de points
    if len(num) >= 2:
        return px.scatter(df, x=num[0], y=num[1], title=f"{num[1]} vs {num[0]}")

    # 4. Un seul nombre : histogramme
    if len(num) == 1:
        return px.histogram(df, x=num[0], title=f"Distribution de {num[0]}")
    return None