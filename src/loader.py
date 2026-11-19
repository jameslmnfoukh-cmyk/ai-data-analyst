import io
import json
import re
import unicodedata
from pathlib import Path

import duckdb
import pandas as pd

# Colonnes qui doivent rester du TEXTE (un code INSEE "01001" perdrait son 0 s'il était lu comme nombre)
FORCE_TEXT = re.compile(r"insee|postal|siret|siren|telephone", re.IGNORECASE)


def clean_name(name) -> str:
    """'Puissance Nominale (kW)' -> 'puissance_nominale_kw'"""
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower() or "col"
    return "c_" + s if s[0].isdigit() else s


def _to_bytes(file) -> bytes:
    """Accepte un chemin ou un fichier uploadé (Streamlit) et renvoie son contenu."""
    if hasattr(file, "read"):
        if hasattr(file, "seek"):
            file.seek(0)
        return file.read()
    return Path(file).read_bytes()


def _sniff_csv(data: bytes):
    """Devine l'encodage et le séparateur (; , tabulation ou |) d'après la 1re ligne."""
    sample = data[:20000]
    text, enc = None, "latin-1"
    for cut in range(4):                       # on coupe jusqu'à 3 octets (caractère tronqué)
        try:
            text, enc = sample[:len(sample) - cut].decode("utf-8-sig"), "utf-8-sig"
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = sample.decode("latin-1")
    lines = text.splitlines()
    first = lines[0] if lines else ""
    sep = max(";,\t|", key=first.count)
    return enc, sep


def _read_csv(data: bytes) -> pd.DataFrame:
    enc, sep = _sniff_csv(data)
    header = pd.read_csv(io.BytesIO(data), sep=sep, encoding=enc, nrows=0).columns
    dtype = {c: str for c in header if FORCE_TEXT.search(str(c))}
    return pd.read_csv(io.BytesIO(data), sep=sep, encoding=enc, dtype=dtype, low_memory=False)


def light_types(df: pd.DataFrame) -> pd.DataFrame:
    """Conversions sûres : texte true/false -> booléen, colonnes 'date' -> datetime."""
    for c in df.columns:
        s = df[c]
        if not (pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s)):
            continue
        nn = s.dropna().astype(str).str.strip().str.lower()
        if nn.empty:
            continue
        if nn.isin(["true", "false"]).all():
            df[c] = s.astype(str).str.strip().str.lower().map({"true": True, "false": False}).astype("boolean")
        elif "date" in c.lower():
            try:
                parsed = pd.to_datetime(s, errors="coerce", format="mixed", utc=True).dt.tz_convert(None)
            except Exception:
                continue
            if parsed.notna().sum() >= 0.8 * len(nn):
                df[c] = parsed
    return df


def stringify_nested(df: pd.DataFrame) -> pd.DataFrame:
    """Colonnes contenant des listes ou des dictionnaires (JSON) -> texte JSON (sinon DuckDB et pandas bloquent)."""
    for c in df.columns:
        s = df[c]
        if not pd.api.types.is_object_dtype(s):
            continue
        sample = s.dropna().head(200)
        if any(isinstance(v, (list, dict)) for v in sample):
            df[c] = s.map(lambda v: json.dumps(v, ensure_ascii=False, default=str)
                          if isinstance(v, (list, dict)) else v)
    return df


def _find_records(obj, depth: int = 0):
    """Trouve la plus grande liste d'objets dans un JSON imbriqué (ex. {"data": {"stations": [...]}})."""
    if isinstance(obj, list):
        return obj
    best = None
    if isinstance(obj, dict) and depth < 4:
        for v in obj.values():
            cand = _find_records(v, depth + 1) if isinstance(v, (dict, list)) else None
            if cand and isinstance(cand[0], dict) and (best is None or len(cand) > len(best)):
                best = cand
    return best


def _read_excel(data: bytes) -> pd.DataFrame:
    """Lit la 1re feuille ; saute les lignes de titre avant l'en-tête (fréquent dans les fichiers INSEE)."""
    sample = pd.read_excel(io.BytesIO(data), header=None, nrows=30)
    header = 0
    for i in range(min(len(sample), 30)):
        row = sample.iloc[i]
        if row.notna().mean() >= 0.6 and row.dropna().map(lambda x: isinstance(x, str)).mean() >= 0.8:
            header = i
            break
    df = pd.read_excel(io.BytesIO(data), header=header)
    return df.dropna(how="all").dropna(axis=1, how="all")


def _read_sqlite(path: str) -> pd.DataFrame:
    """Lit la plus grosse table d'une base SQLite (un chemin est obligatoire)."""
    import sqlite3
    con = sqlite3.connect(path)
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        if not tables:
            raise ValueError("Base SQLite vide.")
        counts = {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
        best = max(counts, key=counts.get)      # on prend la plus grosse table
        return pd.read_sql_query(f'SELECT * FROM "{best}" LIMIT 500000', con)
    finally:
        con.close()


def load_file(file, filename: str) -> pd.DataFrame:
    """Lit CSV, Excel, Parquet, JSON ou SQLite (chemin ou fichier uploadé Streamlit)."""
    ext = Path(filename).suffix.lower()
    if ext in (".sqlite", ".sqlite3", ".db"):
        if hasattr(file, "read"):
            raise ValueError("Pour SQLite, fournis un chemin de fichier.")
        df = _read_sqlite(str(file))
        df.columns = [clean_name(c) for c in df.columns]
        return light_types(stringify_nested(df.loc[:, ~df.columns.duplicated()].copy()))
    data = _to_bytes(file)
    if ext in (".csv", ".txt", ".tsv"):
        df = _read_csv(data)
    elif ext in (".xlsx", ".xls"):
        df = _read_excel(data)
    elif ext == ".parquet":
        df = pd.read_parquet(io.BytesIO(data))
    elif ext == ".json":
        raw = json.loads(data.decode("utf-8-sig"))
        records = _find_records(raw)
        df = pd.json_normalize(records if records else [raw])
    else:
        raise ValueError(f"Format non supporté : {ext}")

    df.columns = [clean_name(c) for c in df.columns]
    df = df.loc[:, ~df.columns.duplicated()].copy()   # évite les colonnes en double
    return light_types(stringify_nested(df))


def make_connection(df: pd.DataFrame, table: str = "data"):
    """Crée une base DuckDB en mémoire contenant le DataFrame."""
    con = duckdb.connect()
    con.register(table, df)
    return con


def schema_text(df: pd.DataFrame, table: str = "data") -> str:
    """Description du schéma donnée au SLM : colonnes, types, exemples, valeurs possibles, min/max."""
    lines = [f"Table `{table}` ({len(df)} lignes). Colonnes :"]
    for c in df.columns:
        s = df[c]
        try:
            ex = [str(x)[:40] for x in s.dropna().value_counts().head(3).index]
        except TypeError:
            ex = [str(x)[:40] for x in s.dropna().astype(str).head(3)]
        line = f"- {c} ({s.dtype}) ex: {ex}"
        is_num = pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)
        is_date = pd.api.types.is_datetime64_any_dtype(s)
        if not is_num and not is_date and not pd.api.types.is_bool_dtype(s) and 0 < s.nunique() <= 15:
            line += f" | valeurs possibles: {sorted(map(str, s.dropna().unique()))}"
        elif is_num and s.notna().any():
            line += f" | min={s.min()}, max={s.max()}"
        elif is_date and s.notna().any():
            line += f" | de {s.min().date()} à {s.max().date()}"
        lines.append(line)
    return "\n".join(lines)