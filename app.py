import tempfile
from pathlib import Path

import streamlit as st

from src.agent import run_agent
from src.loader import load_file, make_connection, schema_text
from src.pipeline import ask

st.set_page_config(page_title="Analyste IA", page_icon="📊", layout="wide")
st.title("📊 Analyste de données IA")


def set_dataset(df, name, path):
    st.session_state.update(df=df, con=make_connection(df), schema=schema_text(df),
                            filename=name, path=str(path), history=[], agent_run=None)


# --- Import ---
up = st.sidebar.file_uploader("Importer un fichier", type=["csv", "xlsx", "parquet", "json", "sqlite", "db"])
if up is not None and st.session_state.get("filename") != up.name:
    path = Path(tempfile.mkdtemp()) / up.name          # copie sur disque pour l'agent
    path.write_bytes(up.getvalue())
    set_dataset(load_file(str(path), up.name), up.name, path)

demo = Path("data/irve.csv")
if demo.exists() and st.sidebar.button("Charger le jeu IRVE (démo)"):
    set_dataset(load_file(str(demo), demo.name), demo.name, demo)

if "df" not in st.session_state:
    st.info("Importe un fichier CSV ou Excel dans la barre latérale pour commencer.")
    st.stop()

df = st.session_state.df
st.sidebar.success(f"{st.session_state.filename} : {len(df)} lignes, {len(df.columns)} colonnes")


def render(res):
    if res.error:
        st.error(res.error)
        if res.sql:
            st.code(res.sql, language="sql")
        return
    st.markdown("**Requête générée**" + (f" (corrigée, essai {res.attempts})" if res.attempts > 1 else ""))
    st.code(res.sql, language="sql")
    st.dataframe(res.df)
    if res.fig is not None:
        st.plotly_chart(res.fig)
    st.markdown("**Synthèse**")
    st.write(res.summary)


ICONS = {"ok": "✅", "retry": "🔁", "error": "❌", "skipped": "⏭️"}


def line(ev):
    return f"{ICONS.get(ev['status'], '•')} **{ev['op']}** : {ev['detail']}"


tab_chat, tab_agent = st.tabs(["💬 Chat", "🤖 Agent autonome"])

# ============ Onglet 1 : chat (Phase 2) ============
with tab_chat:
    with st.expander("Aperçu des données et du schéma"):
        st.dataframe(df.head(20))
        st.code(st.session_state.schema)
    for res in st.session_state.history:
        with st.chat_message("user"):
            st.write(res.question)
        with st.chat_message("assistant"):
            render(res)
    if q := st.chat_input("Pose une question sur tes données…"):
        with st.chat_message("user"):
            st.write(q)
        with st.chat_message("assistant"):
            with st.spinner("Analyse en cours…"):
                res = ask(q, st.session_state.con, st.session_state.schema)
            render(res)
        st.session_state.history.append(res)

# ============ Onglet 2 : agent (Phase 3) ============
with tab_agent:
    request = st.text_area(
        "Demande globale",
        "Fais un diagnostic de ce dataset, nettoie-le, puis donne-moi les principaux enseignements.")
    if st.button("Lancer l'agent", type="primary"):
        with st.status("L'agent travaille…", expanded=True) as status:
            st.session_state.agent_run = run_agent(
                request, st.session_state.path, on_event=lambda ev: st.write(line(ev)))
            status.update(label="Terminé", state="complete")

    run = st.session_state.get("agent_run")
    if run:
        st.subheader("Opérations effectuées")
        for ev in run.journal:
            st.markdown(line(ev))
            if ev.get("sql"):
                st.code(ev["sql"], language="sql")
        for i, (title, table) in enumerate(run.tables):
            st.markdown(f"**{title}**")
            st.dataframe(table, key=f"tab-{i}")
        for i, (title, fig) in enumerate(run.figures):
            st.plotly_chart(fig, key=f"fig-{i}")
        st.subheader("Compte rendu")
        st.write(run.report)