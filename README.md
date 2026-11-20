# Analyste de données IA

Application qui analyse n'importe quel jeu de données (CSV, Excel, JSON, Parquet, SQLite) grâce à un modèle de langage : l'utilisateur pose ses questions en français et un agent autonome sait diagnostiquer, nettoyer et interroger les données, puis présenter ce qu'il a fait.

Projet du cours « L'IA pour l'analyse de données » (2026-2027), réalisé en binôme.

## Fonctionnalités par niveau

| Niveau | Contenu |
|---|---|
| Minimal | 4 notebooks Jupyter (`notebooks/`) : import et diagnostic, nettoyage, exploration, visualisation avec analyse critique (jeu IRVE : bornes de recharge) |
| Optimal | Chat Streamlit : question en français, requête SQL (DuckDB) validée, tableau, graphique Plotly interactif, synthèse écrite par le modèle |
| Avancé | Agent autonome : planifie (diagnostic, nettoyage, requêtes, graphiques), corrige ses erreurs SQL (3 essais) et présente les opérations effectuées |

## Architecture

```text
Utilisateur --> Streamlit (app.py)
                 |
        +--------+---------+
   Onglet Chat          Onglet Agent
        |                    |
  pipeline.ask()       agent.run_agent()
        |                    |  planifie (LLM) -> exécute -> se corrige
        |                    v
        |             Client FastMCP --> Serveur MCP (mcp_server.py)
        |                                  outils : load_dataset, get_schema,
        v                                  profile_data, clean_data,
  text2sql -> validator -> DuckDB <------  run_sql, make_chart
     |                       |
  LLM (Groq / Ollama)   DataFrame pandas
     |
  charts (Plotly) + summarizer (LLM)
```

## Structure du dépôt

| Dossier ou fichier | Rôle |
|---|---|
| `notebooks/` | Niveau minimal : 4 notebooks Jupyter |
| `src/loader.py` | Lecture de CSV, Excel, Parquet, JSON, SQLite et noms de colonnes propres |
| `src/profiler.py`, `src/cleaner.py` | Diagnostic de qualité et nettoyage |
| `src/llm.py` | Couche unique vers le modèle (Groq ou Ollama) |
| `src/text2sql.py` | Question en français vers requête SQL |
| `src/validator.py` | Contrôle de sécurité du SQL |
| `src/charts.py`, `src/summarizer.py` | Graphique automatique et synthèse |
| `src/pipeline.py` | Chaîne complète du chat, avec une auto-correction |
| `src/mcp_server.py` | Serveur FastMCP : les outils de l'agent |
| `src/agent.py` | Agent : plan, exécution, auto-correction, compte rendu |
| `app.py` | Interface Streamlit (onglets Chat et Agent) |
| `tests/` | Tests `pytest` |
| `scripts/benchmark.py` | Banc d'essai sur des datasets inconnus |

## Installation

```powershell
git clone https://github.com/jameslmnfoukh-cmyk/ai-data-analyst.git
cd ai-data-analyst
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Puis renseigner la clé Groq dans `.env` (créée sur console.groq.com). Pour un modèle local à la place : installer Ollama, puis `ollama pull qwen2.5-coder:3b` et mettre `LLM_PROVIDER=ollama` dans `.env`.

Les données ne sont pas versionnées : placer le fichier `irve.csv` (bornes de recharge, source : data.gouv.fr) dans `data/`.

## Lancement

```powershell
streamlit run app.py        # application
jupyter lab                 # notebooks
python -m pytest tests -v   # tests
python -m scripts.benchmark # banc d'essai (fichiers dans data/unknown/)
```

## Choix techniques

- **Couche `llm.py` à fournisseur interchangeable** : le même code fonctionne avec Groq (API) ou Ollama (modèle local quantifié 4 bits). On bascule en changeant `LLM_PROVIDER` dans `.env`.
- **DuckDB** : exécute du SQL directement sur un DataFrame pandas, très rapide, et un SQL se valide avant exécution (contrairement à du code pandas libre).
- **Plan JSON avec plan de secours** : un petit modèle appelle mal les outils en mode libre. Un plan structuré est plus fiable, et si le JSON est invalide, un plan par défaut (diagnostic, nettoyage, requête, graphique) garantit un résultat.
- **FastMCP** : les outils (chargement, diagnostic, nettoyage, SQL, graphique) sont découplés du modèle : on peut changer de modèle sans les toucher.
- **Valeurs aberrantes signalées, pas corrigées** : un outlier peut être une vraie valeur. On le signale sans fausser les résultats.
- **Auto-correction** : si DuckDB renvoie une erreur (colonne inventée, syntaxe), l'erreur est renvoyée au modèle avec la requête fautive, jusqu'à 3 essais côté agent.

## Sécurité

Le validateur (`src/validator.py`) applique 4 contrôles avant toute exécution :

1. une seule requête ;
2. de type SELECT uniquement (analyse syntaxique avec `sqlglot`) ;
3. uniquement les tables autorisées ;
4. mots-clés dangereux bloqués (DROP, COPY, ATTACH, `read_csv`...).

Les résultats sont limités à 1000 lignes, et le serveur MCP ne lit que `data/` et le dossier temporaire. Les clés d'API restent dans `.env`, ignoré par Git.

## Résultats

Banc d'essai sur 4 datasets inconnus de formats différents (`benchmark_groq.csv`) :

| Fichier | Format | Statut | Requêtes OK | Retries | Échecs | Secondes |
|---|---|---|---|---|---|---|
| communes-france-2026 | Parquet | ok | 3 | 0 | 0 | 38,3 |
| decp-2026 | JSON imbriqué | ok | 2 | 0 | 0 | 61,6 |
| meal | SQLite | ok | 3 | 0 | 0 | 75,5 |
| retail_data | SQLite | ok | 3 | 0 | 0 | 27,1 |

Comparaison de deux modèles sur les mêmes fichiers :

| Modèle | Fichiers OK | Requêtes OK | Retries | Temps moyen |
|---|---|---|---|---|
| Groq gpt-oss-20b | 4/4 | 11 | 0 | 50,6 s |
| Groq gpt-oss-120b | 4/4 | 12 | 0 | 48,2 s |

Les deux modèles sont aussi fiables sur ces fichiers ; nous retenons le plus léger (20B). Les temps varient avec le réseau et la longueur du plan choisi par le modèle. « ok » signifie que l'agent est allé au bout sans abandonner, pas que chaque réponse a été vérifiée une à une.

Des tests automatiques (`pytest`) couvrent le validateur SQL, le chargement des fichiers, le choix des graphiques, le nettoyage, le plan de l'agent et l'auto-correction.

## Limites et perspectives

- un seul jeu de données en mémoire à la fois, et une seule table par base SQLite (la plus grosse, 500 000 lignes maximum : la table `sales` de `retail_data.db` en compte 520 100) ;
- un modèle peut se tromper sur une question complexe ou ambiguë ; la synthèse peut mal interpréter un chiffre ;
- le modèle local (Ollama, Qwen2.5-Coder 3B) n'a pas été évalué : la machine de développement dispose de 8 Go de RAM, insuffisant pour une démonstration fluide. L'architecture permet de basculer vers un modèle local en changeant `LLM_PROVIDER` dans `.env` ;
- la justesse des réponses a été vérifiée à la main sur un échantillon, pas automatiquement ;
- pas d'authentification ni de multi-utilisateurs ;
- pistes : plusieurs tables avec jointures, mode text-to-pandas, mémoire de conversation, évaluation automatique avec des questions de référence.

## Auteurs et répartition du travail

- **Mohamed Amine Ben Ammar** : ( notebooks, loader, charts, agent)
- **Wasim ghariani** : (  text2sql, validator, serveur MCP, tests)

