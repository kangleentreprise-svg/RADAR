"""
Moteur de détection — applique réellement les règles de fiabilité définies dans
les mini-prompts 4 et 7 (classification de confiance, dédoublonnage) à des
documents bruts venant des connecteurs, pour produire de vraies opportunités en base.

C'est la pièce qui manquait dans la version précédente du projet : jusqu'ici, les
opportunités étaient écrites à la main dans seed.py. Ici, elles sont calculées à
partir de documents réels.
"""
from db import get_db
from datetime import datetime, timezone
import difflib

SOURCES_OFFICIELLES = {"SIGMAP/SBEE", "SIGMAP", "BRVM", "Journal Officiel", "BCEAO"}


STOPWORDS = {"de","des","du","la","le","les","un","une","et","en","au","aux","pour","par",
             "sur","dans","à","d","l","avec","ou","non","sa","son","ses","au profit"}


def keywords_of(text: str) -> set:
    """Mots significatifs d'un titre (hors mots vides), utilisés pour détecter
    si deux documents distincts parlent probablement du même sujet."""
    words = [w.strip(".,;:()'\"").lower() for w in (text or "").split()]
    return {w for w in words if len(w) > 3 and w not in STOPWORDS}


def count_corroborating_sources(doc: dict, other_docs: list[dict], conn) -> int:
    """
    Compte les documents INDÉPENDANTS (source différente de doc) qui partagent
    au moins 2 mots-clés significatifs et le même secteur — c'est-à-dire qui
    parlent probablement du même sujet vu par une autre source.

    Ne compte que du contenu réellement détecté (documents du même lot d'ingestion,
    ou opportunités déjà en base dont l'id commence par 'real_'). Le pool de
    démonstration (id 'opp01'...'opp12', écrit à la main) est explicitement exclu :
    des données fictives ne doivent jamais servir à 'confirmer' un vrai signal.
    """
    doc_kw = keywords_of(doc.get("titre", ""))
    if not doc_kw:
        return 0
    count = 0

    for other in other_docs:
        if other is doc or other.get("source") == doc.get("source"):
            continue
        if other.get("secteur_probable") != doc.get("secteur_probable"):
            continue
        if len(doc_kw & keywords_of(other.get("titre", ""))) >= 2:
            count += 1

    rows = conn.execute("""
        SELECT titre, secteur FROM opportunities
        WHERE id LIKE 'real_%' AND secteur = ?
    """, (doc.get("secteur_probable"),)).fetchall()
    for row in rows:
        if len(doc_kw & keywords_of(row["titre"])) >= 2:
            count += 1

    return count


def classify_confidence(document: dict, corroborating_count: int) -> str:
    """Règle du mini-prompt 4 : une source officielle datée suffit pour 'confirme'.
    Sans source officielle, il faut au moins 2 sources indépendantes pour 'corrobore'."""
    if document.get("source") in SOURCES_OFFICIELLES:
        return "confirme"
    if corroborating_count >= 2:
        return "corrobore"
    return "signal_faible"


def is_duplicate(titre: str, existing_titles: list[str], threshold: float = 0.82) -> str | None:
    """Dédoublonnage sémantique approximatif (mini-prompt 7) : similarité de texte,
    pas seulement égalité stricte, pour éviter deux fiches sur le même avis reformulé."""
    for existing in existing_titles:
        ratio = difflib.SequenceMatcher(None, titre.lower(), existing.lower()).ratio()
        if ratio >= threshold:
            return existing
    return None


def ingest_documents(documents: list[dict]) -> dict:
    """
    Point d'entrée principal du moteur. Prend une liste de documents (au format
    renvoyé par les connecteurs, voir connectors/sigmap_sbee.py) et :
    1. écarte les doublons d'opportunités déjà en base
    2. classe chaque document par niveau de confiance
    3. insère les nouvelles opportunités et leurs sources
    4. génère les alertes correspondantes
    Retourne un résumé (combien insérées, combien ignorées comme doublons).
    """
    conn = get_db()
    existing = conn.execute("SELECT id, titre FROM opportunities").fetchall()
    existing_titles = [r["titre"] for r in existing]

    inserted, skipped_duplicates, errors = [], [], []
    now = datetime.now(timezone.utc).isoformat()

    for doc in documents:
        titre = doc.get("titre")
        if not titre:
            errors.append({"reason": "titre manquant", "document_id": doc.get("document_id")})
            continue

        dup = is_duplicate(titre, existing_titles)
        if dup:
            skipped_duplicates.append({"titre": titre, "doublon_de": dup})
            continue

        niveau_confiance = classify_confidence(doc, count_corroborating_sources(doc, documents, conn))
        opp_id = f"real_{doc.get('document_id') or abs(hash(titre))}"

        try:
            conn.execute("""
                INSERT OR IGNORE INTO opportunities
                (id, titre, secteur, localisation, niveau_confiance, echeance, description,
                 justification_croisement, date_detection, action_suggeree, statut, is_active)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,1)
            """, (
                opp_id, titre, doc.get("secteur_probable", "Services publics"),
                doc.get("localisation", "National"), niveau_confiance, doc.get("echeance"),
                doc.get("description", titre),
                f"Avis publié par {doc.get('source')} le {doc.get('date_publication') or 'date inconnue'}.",
                now,
                "Consulter l'avis complet et vérifier les conditions d'éligibilité avant de candidater.",
                "nouveau",
            ))
            conn.execute("""
                INSERT INTO sources (opportunity_id, nom, date_publication, reference_ou_lien, document_id)
                VALUES (?,?,?,?,?)
            """, (
                opp_id, doc.get("source", "Source inconnue"),
                doc.get("date_publication") or now[:10],
                doc.get("reference_ou_lien"), doc.get("document_id", opp_id),
            ))
            label = "Nouvelle opportunité confirmée" if niveau_confiance == "confirme" else "Nouveau signal"
            conn.execute("INSERT INTO alerts (texte, date_creation, lu) VALUES (?,?,0)",
                         (f"{label} : {titre} — {doc.get('secteur_probable', 'Services publics')}", now))
            inserted.append({"id": opp_id, "titre": titre, "niveau_confiance": niveau_confiance})
            existing_titles.append(titre)
        except Exception as e:
            errors.append({"reason": str(e), "titre": titre})

    conn.commit()
    conn.close()
    return {"inserted": inserted, "skipped_duplicates": skipped_duplicates, "errors": errors}
