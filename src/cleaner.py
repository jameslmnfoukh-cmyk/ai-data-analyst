import warnings

import numpy as np
import pandas as pd

# Valeurs qui veulent dire « manquant » sans être vides (ex. IRVE : "inconnu")
INCONNU = {"", "inconnu", "inconnue", "accessibilité inconnue", "n/a", "na", "nan", "null", "none"}
# Une vraie date ressemble à 2024-05-03, 03/05/2024 ou 2024-05-03T10:00 (pas à "ST-30")
DATE_RE = r"^\s*(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})"

def _is_text(s: pd.Series) -> bool:
    return pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s)


def _is_num(s: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)


def _looks_like_dates(s: pd.Series) -> bool:
    nn = s.dropna().astype(str)
    if nn.empty:
        return False
    sample = nn.head(200)
    if sample.str.match(DATE_RE).mean() < 0.9:
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce", format="mixed", utc=True)
    return parsed.notna().mean() >= 0.9


def clean_df(df: pd.DataFrame, seuil_vide: float = 0.6):
    """Renvoie (DataFrame nettoyé, rapport des actions)."""
    out = df.copy()
    rapport = {"lignes_avant": len(out)}

    # 1. Colonnes presque vides ou constantes
    vides = [c for c in out.columns if out[c].isna().mean() > seuil_vide]
    out = out.drop(columns=vides)
    constantes = [c for c in out.columns if out[c].astype(str).nunique(dropna=False) <= 1]
    out = out.drop(columns=constantes)
    rapport["colonnes_supprimees"] = vides + constantes

    # 2. Doublons
    avant = len(out)
    try:
        out = out.drop_duplicates()
    except TypeError:
        pass
    rapport["doublons_supprimes"] = avant - len(out)

    # 3. Texte : espaces superflus, chaînes vides et « inconnu » -> valeur manquante
    masques = 0
    for c in [c for c in out.columns if _is_text(out[c])]:
        s = out[c]
        txt = s.astype(str).str.strip()
        bad = s.isna() | txt.str.lower().isin(INCONNU)
        masques += int((bad & s.notna()).sum())
        out[c] = txt.where(~bad, np.nan)
    rapport["valeurs_inconnues_normalisees"] = masques

    # 4. Dates : on convertit les colonnes texte qui en sont vraiment
    dates = []
    for c in [c for c in out.columns if _is_text(out[c])]:
        if _looks_like_dates(out[c]):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                out[c] = pd.to_datetime(out[c], errors="coerce", format="mixed", utc=True).dt.tz_convert(None)
            dates.append(c)
    rapport["dates_converties"] = dates

    # 5. Imputation : médiane (nombres), "Inconnu" (texte). Les dates et booléens restent vides.
    imputes = {}
    for c in out.columns:
        n = int(out[c].isna().sum())
        if n == 0:
            continue
        if _is_num(out[c]):
            out[c] = out[c].fillna(out[c].median())
        elif _is_text(out[c]):
            out[c] = out[c].fillna("Inconnu")
        else:
            continue
        imputes[c] = n
    rapport["valeurs_imputees"] = imputes

    # 6. Outliers : signalés, pas modifiés
    outliers = {}
    for c in [c for c in out.columns if _is_num(out[c])]:
        s = out[c]
        q1, q3 = s.quantile([0.25, 0.75])
        iqr = q3 - q1
        n = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
        if n:
            outliers[c] = n
    rapport["outliers_signales"] = outliers
    rapport["lignes_apres"] = len(out)
    return out, rapport