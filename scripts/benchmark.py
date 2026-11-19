import csv
import time
from pathlib import Path

from src.agent import run_agent

REQUEST = "Fais un diagnostic, nettoie le dataset puis donne-moi les principaux enseignements."
rows = []
for f in sorted(Path("data/unknown").glob("*")):
    if not f.is_file():
        continue
    t0 = time.time()
    try:
        r = run_agent(REQUEST, str(f))
        queries_ok = sum(e["op"] == "query" and e["status"] == "ok" for e in r.journal)
        retries = sum(e["status"] == "retry" for e in r.journal)
        errors = sum(e["status"] == "error" for e in r.journal)
        rows.append([f.name, "ok" if errors == 0 else "partiel", queries_ok, retries, errors, round(time.time() - t0, 1)])
    except Exception as e:
        print(f.name, "CRASH :", e)
        rows.append([f.name, "crash", 0, 0, 0, round(time.time() - t0, 1)])

with open("benchmark.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["fichier", "statut", "requetes_ok", "retries", "echecs", "secondes"])
    w.writerows(rows)
print(open("benchmark.csv", encoding="utf-8").read())