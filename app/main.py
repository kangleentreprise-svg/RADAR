"""
Radar — API backend
Implémente les endpoints REST correspondant au prompt technique JSON
et aux règles définies dans les 10 mini-prompts (voir synthese_projet_complete.md).
"""
from flask import Flask, jsonify, request, send_from_directory
from db import get_db, init_db
import random
import os
from datetime import datetime, timedelta

app = Flask(__name__, static_folder="static", static_url_path="")
init_db()

def ensure_seeded():
    """Peuple automatiquement la base au premier démarrage — indispensable en production,
    où il n'y a pas toujours d'accès shell pour lancer seed.py manuellement."""
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) AS n FROM opportunities").fetchone()["n"]
    conn.close()
    if count == 0:
        import seed
        seed.run()

ensure_seeded()

def run_scheduled_scan():
    """Exécute un scan réel (SIGMAP + presse + BRVM) et journalise le résultat."""
    from connectors import sigmap_sbee, presse_rss, brvm
    import engine as engine_module
    documents = []
    for connector in (sigmap_sbee, presse_rss):
        try:
            documents.extend(connector.fetch_new_documents())
        except Exception as e:
            print(f"[scan planifié] échec sur {connector.__name__} : {e}")
    try:
        conn = get_db()
        brvm_result = brvm.fetch_and_sync(conn)
        conn.close()
        documents.extend(brvm_result["dividend_documents"])
    except Exception as e:
        print(f"[scan planifié] échec sur brvm : {e}")
    if not documents:
        print("[scan planifié] aucun document récupéré.")
        return
    result = engine_module.ingest_documents(documents)
    print(f"[scan planifié] {len(result['inserted'])} nouvelle(s) opportunité(s), "
          f"{len(result['skipped_duplicates'])} doublon(s) ignoré(s).")

def start_scheduler_if_enabled():
    """
    Planificateur intégré, désactivé par défaut (ENABLE_SCHEDULER=true pour l'activer).

    Recommandation honnête : avec plusieurs workers gunicorn (-w 2 ou plus), CHAQUE
    worker démarrerait son propre thread de planification, ce qui multiplierait les
    scans. Pour une vraie mise en production, préférer un cron externe (le "Cron Job"
    de Render, ou un service comme cron-job.org) qui appelle POST /api/scan/real à
    intervalle régulier — plus simple, plus fiable, pas de risque de doublon de threads.
    Ce planificateur intégré convient à un déploiement à un seul worker (gunicorn -w 1).
    """
    if os.environ.get("ENABLE_SCHEDULER", "false").lower() != "true":
        return
    import threading, time
    interval_minutes = float(os.environ.get("SCAN_INTERVAL_MINUTES", "360"))

    def loop():
        while True:
            time.sleep(interval_minutes * 60)
            run_scheduled_scan()

    threading.Thread(target=loop, daemon=True).start()
    print(f"[scheduler] activé — scan automatique toutes les {interval_minutes} minutes.")

start_scheduler_if_enabled()

@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response

@app.route("/api/<path:_any>", methods=["OPTIONS"])
def cors_preflight(_any):
    return "", 204

# ---------- Front-end (même origine, aucune config CORS nécessaire en production) ----------

@app.get("/")
def serve_index():
    return send_from_directory(app.static_folder, "index.html")

# ---------- Utilitaires ----------

def row_to_opportunity(row, conn):
    sources = conn.execute(
        "SELECT nom, date_publication, reference_ou_lien, document_id FROM sources WHERE opportunity_id=?",
        (row["id"],)
    ).fetchall()
    return {
        "id": row["id"],
        "titre": row["titre"],
        "secteur": row["secteur"],
        "localisation": row["localisation"],
        "niveau_confiance": row["niveau_confiance"],
        "echeance": row["echeance"],
        "description": row["description"],
        "justification_croisement": row["justification_croisement"],
        "sources": [dict(s) for s in sources],
        "date_detection": row["date_detection"],
        "action_suggeree": row["action_suggeree"],
        "statut": row["statut"],
        "doublon_de": row["doublon_de"],
        "followed": bool(row["followed"]),
        "dismissed": bool(row["dismissed"]),
    }

CONFIDENCE_ORDER = {"confirme": 0, "corrobore": 1, "signal_faible": 2}

# ---------- Santé ----------

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "radar-benin-backend"}

# ---------- Opportunités ----------

@app.get("/api/search")
def smart_search():
    """
    Moteur de recherche unifié sur toutes les données de l'app (opportunités, actualité, BRVM).
    Génère une synthèse + des suggestions cliquables pour poursuivre la recherche.
    Si ANTHROPIC_API_KEY est configurée en variable d'environnement, la synthèse est
    générée par un vrai modèle IA (grounded strictement sur les résultats trouvés) ;
    sinon, repli sur une synthèse simple basée sur les données elles-mêmes.
    """
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"query": "", "results": [], "synthese": "", "suggestions": []})

    conn = get_db()
    terms = [t for t in q.lower().split() if t]

    def score(text):
        text = text.lower()
        return sum(text.count(t) for t in terms)

    results = []

    for row in conn.execute("SELECT * FROM opportunities WHERE is_active=1 AND dismissed=0").fetchall():
        blob = f"{row['titre']} {row['description']} {row['secteur']} {row['localisation']}"
        s = score(blob)
        if s > 0:
            results.append({"type": "opportunite", "score": s, "id": row["id"], "titre": row["titre"],
                             "secteur": row["secteur"], "extrait": row["description"],
                             "niveau_confiance": row["niveau_confiance"]})

    for row in conn.execute("SELECT * FROM actualite_business ORDER BY id DESC").fetchall():
        blob = f"{row['fait']} {row['implication']}"
        s = score(blob)
        if s > 0:
            results.append({"type": "actualite", "score": s, "id": row["id"], "titre": row["fait"],
                             "secteur": None, "extrait": row["implication"], "niveau_confiance": None})

    for row in conn.execute("SELECT * FROM brvm_valeurs").fetchall():
        blob = f"{row['nom']} {row['code']}"
        s = score(blob)
        if s > 0:
            results.append({"type": "brvm", "score": s, "id": row["code"], "titre": row["nom"],
                             "secteur": "BRVM", "extrait": f"{row['cours']} FCFA ({row['variation_pct']}%)",
                             "niveau_confiance": None})

    results.sort(key=lambda r: -r["score"])
    results = results[:12]

    secteurs_trouves = list(dict.fromkeys([r["secteur"] for r in results if r["secteur"] and r["secteur"] != "BRVM"]))[:3]
    suggestions = []
    for s in secteurs_trouves:
        suggestions.append(f"Autres opportunités en {s}")
        suggestions.append(f"Actualité récente liée à {s}")
    if any(r["type"] == "brvm" for r in results):
        suggestions.append("Voir toutes les valeurs BRVM suivies")
    suggestions.append("Uniquement les opportunités confirmées")
    suggestions = suggestions[:5]

    synthese = generate_synthesis(q, results)
    conn.close()
    return jsonify({"query": q, "results": results, "synthese": synthese, "suggestions": suggestions})


def generate_synthesis(query, results):
    """Synthèse de secours basée sur les données elles-mêmes (aucune invention).
    Remplacée par un vrai appel IA si ANTHROPIC_API_KEY est configurée (voir README)."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if api_key:
        try:
            return call_real_ai_synthesis(query, results, api_key)
        except Exception:
            pass  # repli silencieux sur la synthèse locale si l'appel échoue

    if not results:
        return f"Aucun résultat trouvé pour « {query} » dans les données actuellement suivies."
    top = results[:3]
    lignes = "; ".join(f"{r['titre']} ({r['secteur'] or 'BRVM'})" for r in top)
    return f"{len(results)} résultat(s) trouvé(s) pour « {query} ». Les plus pertinents : {lignes}."


def call_real_ai_synthesis(query, results, api_key):
    """Appelle une API IA réelle pour synthétiser les résultats — nécessite une clé
    valide en variable d'environnement ANTHROPIC_API_KEY sur le serveur de déploiement.
    Le modèle ne reçoit QUE les résultats déjà trouvés en base (règle zéro invention)."""
    import json as _json
    import urllib.request

    context = "\n".join(f"- [{r['type']}] {r['titre']} : {r['extrait']}" for r in results[:8])
    prompt = (
        f"Résultats trouvés pour la recherche \"{query}\" :\n{context}\n\n"
        "Rédige une synthèse de 2 à 3 phrases en français, en te basant STRICTEMENT "
        "sur ces résultats, sans inventer d'information absente de cette liste."
    )
    payload = _json.dumps({
        "model": os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-5"),
        "max_tokens": 300,
        "messages": [{"role": "user", "content": prompt}]
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = _json.loads(resp.read().decode("utf-8"))
        return "".join(block.get("text", "") for block in data.get("content", []))


@app.get("/api/sectors")
def list_sectors():
    """Renvoie tous les secteurs couverts, y compris ceux encore en réserve —
    corrige le bug où les filtres n'affichaient que les secteurs déjà actifs."""
    conn = get_db()
    rows = conn.execute("SELECT DISTINCT secteur FROM opportunities ORDER BY secteur").fetchall()
    conn.close()
    return jsonify({"secteurs": [r["secteur"] for r in rows]})

@app.get("/api/opportunities")
def list_opportunities():
    conn = get_db()
    secteur = request.args.get("secteur")
    q = request.args.get("q", "").lower()

    rows = conn.execute("SELECT * FROM opportunities WHERE is_active=1 AND dismissed=0").fetchall()
    profile = conn.execute("SELECT secteurs_preferes FROM profile WHERE id=1").fetchone()
    import json as _json
    preferred = _json.loads(profile["secteurs_preferes"]) if profile else []

    items = [row_to_opportunity(r, conn) for r in rows]

    if secteur and secteur != "all":
        items = [i for i in items if i["secteur"] == secteur]
    if q:
        items = [i for i in items if q in (i["titre"] + i["description"] + i["localisation"]).lower()]

    items.sort(key=lambda i: (0 if i["secteur"] in preferred else 1, CONFIDENCE_ORDER.get(i["niveau_confiance"], 9)))
    conn.close()
    return jsonify({"opportunites": items, "total": len(items)})

@app.get("/api/opportunities/<opp_id>")
def get_opportunity(opp_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM opportunities WHERE id=?", (opp_id,)).fetchone()
    if not row:
        return {"error": "not_found"}, 404
    result = row_to_opportunity(row, conn)
    conn.close()
    return jsonify(result)

@app.post("/api/opportunities/<opp_id>/follow")
def follow_opportunity(opp_id):
    conn = get_db()
    row = conn.execute("SELECT followed FROM opportunities WHERE id=?", (opp_id,)).fetchone()
    if not row:
        return {"error": "not_found"}, 404
    new_val = 0 if row["followed"] else 1
    conn.execute("UPDATE opportunities SET followed=? WHERE id=?", (new_val, opp_id))
    conn.commit()
    conn.close()
    return {"id": opp_id, "followed": bool(new_val)}

@app.post("/api/opportunities/<opp_id>/dismiss")
def dismiss_opportunity(opp_id):
    conn = get_db()
    row = conn.execute("SELECT id FROM opportunities WHERE id=?", (opp_id,)).fetchone()
    if not row:
        return {"error": "not_found"}, 404
    conn.execute("UPDATE opportunities SET dismissed=1 WHERE id=?", (opp_id,))
    conn.commit()
    conn.close()
    return {"id": opp_id, "dismissed": True}

@app.get("/api/opportunities/followed")
def get_followed():
    conn = get_db()
    rows = conn.execute("SELECT * FROM opportunities WHERE followed=1").fetchall()
    items = [row_to_opportunity(r, conn) for r in rows]
    conn.close()
    return jsonify({"opportunites": items})

# ---------- Scan ----------

@app.post("/api/scan/real")
def run_real_scan():
    """
    Scan RÉEL : combine désormais TROIS connecteurs indépendants — SIGMAP/SBEE
    (marchés publics), la presse (RSS) et BRVM (cours + annonces de dividendes)
    — avant de les faire passer par le moteur de croisement. Les cours BRVM sont
    aussi synchronisés directement dans la table brvm_valeurs (données de marché,
    pas des 'opportunités' au sens du moteur).
    """
    from connectors import sigmap_sbee, presse_rss, brvm
    import engine as engine_module

    documents = []
    connector_errors = []
    brvm_sync_info = {"prices_updated": 0, "dividend_documents": 0}

    try:
        documents.extend(sigmap_sbee.fetch_new_documents())
    except Exception as e:
        connector_errors.append(f"SIGMAP/SBEE : {e}")

    try:
        documents.extend(presse_rss.fetch_new_documents())
    except Exception as e:
        connector_errors.append(f"Presse RSS : {e}")

    try:
        conn = get_db()
        brvm_result = brvm.fetch_and_sync(conn)
        conn.close()
        documents.extend(brvm_result["dividend_documents"])
        brvm_sync_info = {"prices_updated": brvm_result["prices_updated"],
                           "dividend_documents": len(brvm_result["dividend_documents"])}
    except Exception as e:
        connector_errors.append(f"BRVM : {e}")

    if not documents:
        return jsonify({
            "success": False,
            "message": "Aucun document récupéré. " + " | ".join(connector_errors) if connector_errors
                       else "Aucun contenu pertinent trouvé sur les sources.",
            "brvm_sync": brvm_sync_info,
            "inserted": [], "skipped_duplicates": []
        }), 502 if connector_errors else 200

    result = engine_module.ingest_documents(documents)
    return jsonify({
        "success": True,
        "documents_recuperes": len(documents),
        "connector_errors": connector_errors,
        "brvm_sync": brvm_sync_info,
        "inserted": result["inserted"],
        "skipped_duplicates": result["skipped_duplicates"],
        "errors": result["errors"],
        "message": f"{len(result['inserted'])} nouvelle(s) opportunité(s) réelle(s) détectée(s) sur {len(documents)} documents analysés (SIGMAP + presse + BRVM)."
    })


@app.post("/api/scan/run")
def run_scan():
    """
    Simule l'exécution d'un scan : active jusqu'à 2 opportunités en réserve,
    génère des alertes pour les niveaux 'confirme', met à jour les métadonnées.
    Dans une vraie mise en production, cet endpoint serait déclenché par un
    scheduler (cron / Celery beat) après passage du pipeline d'ingestion réel.
    """
    conn = get_db()
    inactive = conn.execute("SELECT id, titre, secteur, niveau_confiance FROM opportunities WHERE is_active=0 LIMIT 2").fetchall()

    now = datetime.utcnow().isoformat()
    newly_activated = []
    for row in inactive:
        conn.execute("UPDATE opportunities SET is_active=1, date_detection=? WHERE id=?", (now, row["id"]))
        label = "Nouvelle opportunité confirmée" if row["niveau_confiance"] == "confirme" else "Nouveau signal"
        text = f"{label} : {row['titre']} — {row['secteur']}"
        conn.execute("INSERT INTO alerts (texte, date_creation, lu) VALUES (?,?,0)", (text, now))
        newly_activated.append(row["id"])

    doc_delta = random.randint(120, 200)
    conn.execute("""
        UPDATE scan_metadata SET date_scan=?, nombre_documents_analyses = nombre_documents_analyses + ?
        WHERE id=1
    """, (now, doc_delta))

    conn.commit()
    meta = conn.execute("SELECT * FROM scan_metadata WHERE id=1").fetchone()
    conn.close()

    return jsonify({
        "scan_metadata": {
            "date_scan": meta["date_scan"],
            "nombre_documents_analyses": meta["nombre_documents_analyses"],
            "anomalie_pipeline": bool(meta["anomalie_pipeline"]),
            "message_anomalie": meta["message_anomalie"],
        },
        "nouvelles_opportunites": newly_activated,
        "message": f"{len(newly_activated)} nouvelle(s) opportunité(s) activée(s)." if newly_activated
                   else "Aucun nouveau signal disponible dans la réserve — réservoir de démonstration épuisé."
    })

# ---------- Actualité business ----------

@app.get("/api/news")
def get_news():
    conn = get_db()
    rows = conn.execute("SELECT fait, implication, date_scan FROM actualite_business ORDER BY id DESC LIMIT 8").fetchall()
    conn.close()
    return jsonify({"actualite_business": [dict(r) for r in rows]})

# ---------- BRVM ----------

@app.get("/api/brvm")
def get_brvm():
    conn = get_db()
    rows = conn.execute("SELECT * FROM brvm_valeurs").fetchall()
    conn.close()
    return jsonify({
        "valeurs_suivies": [dict(r) for r in rows],
        "correlations_sectorielles": [{
            "secteur": "Services financiers",
            "commentaire": "Le maintien du taux directeur de la BCEAO ce trimestre pourrait historiquement être corrélé à une stabilité des valeurs bancaires cotées.",
        }],
        "disclaimer": "Information factuelle, ne constitue pas un conseil en investissement. Pour toute décision d'exécution, contactez une société de gestion et d'intermédiation (SGI) agréée."
    })

# ---------- Alertes ----------

@app.get("/api/alerts")
def get_alerts():
    conn = get_db()
    rows = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 20").fetchall()
    conn.close()
    return jsonify({"alerts": [dict(r) for r in rows]})

@app.post("/api/alerts/read")
def mark_alerts_read():
    conn = get_db()
    conn.execute("UPDATE alerts SET lu=1")
    conn.commit()
    conn.close()
    return {"status": "ok"}

# ---------- Profil ----------

@app.get("/api/profile")
def get_profile():
    conn = get_db()
    row = conn.execute("SELECT secteurs_preferes FROM profile WHERE id=1").fetchone()
    conn.close()
    return jsonify({"secteurs_preferes": row["secteurs_preferes"]})

@app.post("/api/profile")
def set_profile():
    import json as _json
    data = request.get_json(force=True)
    secteurs = data.get("secteurs_preferes", [])
    conn = get_db()
    conn.execute("UPDATE profile SET secteurs_preferes=? WHERE id=1", (_json.dumps(secteurs),))
    conn.commit()
    conn.close()
    return {"secteurs_preferes": secteurs}

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)
