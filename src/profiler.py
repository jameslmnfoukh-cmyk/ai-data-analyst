import pandas as pd


def _nunique(s: pd.Series) -> int:
    try:
        return int(s.nunique())
    except TypeError:             # colonnes contenant des listes/dicts (JSON)
        return int(s.astype(str).nunique())


def profile_df(df: pd.DataFrame) -> dict:
    cols = []
    for c in df.columns:
        s = df[c]
        info = {"nom": c, "type": str(s.dtype),
                "completude_pct": round(float(s.notna().mean() * 100), 1),
                "valeurs_uniques": _nunique(s)}
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s) and s.notna().any():
            q1, q3 = s.quantile([0.25, 0.75])
            iqr = q3 - q1
            info.update(
                min=float(s.min()), max=float(s.max()), moyenne=round(float(s.mean()), 2),
                negatifs=int((s < 0).sum()),
                outliers_iqr=int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum()))
        cols.append(info)
    try:
        doublons = int(df.duplicated().sum())
    except TypeError:
        doublons = 0
    return {
        "lignes": len(df), "colonnes": len(df.columns), "doublons": doublons,
        "manquants_total": int(df.isna().sum().sum()),
        "colonnes_constantes": [c["nom"] for c in cols if c["valeurs_uniques"] <= 1],
        "colonnes_tres_vides": [c["nom"] for c in cols if c["completude_pct"] < 40],
        "colonnes_avec_outliers": [c["nom"] for c in cols if c.get("outliers_iqr", 0) > 0],
        "detail": cols,
    }