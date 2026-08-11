"""
Prouve que count_corroborating_sources() détecte réellement le recoupement entre
sources indépendantes, au lieu de la valeur figée à 1 qui existait avant (bug corrigé).
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from db import get_db, init_db
from engine import count_corroborating_sources, classify_confidence, ingest_documents

DB_TEST_PATH = os.path.join(os.path.dirname(__file__), "..", "app", "radar.db")


def run_tests():
    if os.path.exists(DB_TEST_PATH):
        os.remove(DB_TEST_PATH)
    init_db()
    conn = get_db()

    # Une seule mention isolée -> pas de corroboration -> signal_faible
    doc_isole = {"titre": "Rumeur de projet routier à Kandi", "secteur_probable": "BTP", "source": "Presse locale"}
    n = count_corroborating_sources(doc_isole, [doc_isole], conn)
    assert n == 0, f"attendu 0, obtenu {n}"
    assert classify_confidence(doc_isole, n) == "signal_faible"
    print("Cas 1 (mention isolée) -> signal_faible : OK")

    # Deux sources indépendantes parlant du même sujet -> doit compter 1 chacune (pas encore corrobore, seuil=2)
    docA = {"titre": "Construction pont sur l'Ouémé annoncée", "secteur_probable": "BTP", "source": "Presse locale"}
    docB = {"titre": "Pont Ouémé construction financement BAD", "secteur_probable": "BTP", "source": "Rapport BAD"}
    n_A = count_corroborating_sources(docA, [docA, docB], conn)
    assert n_A == 1, f"attendu 1, obtenu {n_A}"
    assert classify_confidence(docA, n_A) == "signal_faible", "1 seule corroboration ne suffit pas encore"
    print("Cas 2 (2 sources, 1 recoupement) -> signal_faible (seuil non atteint) : OK")

    # Trois sources indépendantes -> chacune est corroborée par les 2 autres -> corrobore
    docC = {"titre": "Pont sur l'Ouémé : travaux financés par la BAD", "secteur_probable": "BTP", "source": "24h au Bénin"}
    n_A3 = count_corroborating_sources(docA, [docA, docB, docC], conn)
    assert n_A3 == 2, f"attendu 2, obtenu {n_A3}"
    assert classify_confidence(docA, n_A3) == "corrobore"
    print("Cas 3 (3 sources indépendantes) -> corrobore : OK")

    # Une source officielle -> confirme, même sans aucune corroboration
    doc_officiel = {"titre": "Avis unique SIGMAP", "secteur_probable": "Énergie", "source": "SIGMAP/SBEE"}
    assert classify_confidence(doc_officiel, 0) == "confirme"
    print("Cas 4 (source officielle isolée) -> confirme : OK")

    # Le pool de démonstration ne doit JAMAIS compter comme corroboration
    conn.execute("""INSERT INTO opportunities
        (id, titre, secteur, localisation, niveau_confiance, description, justification_croisement,
         date_detection, action_suggeree, statut, is_active)
        VALUES ('opp01','Pont Ouémé construction fictive','BTP','National','corrobore',
                'desc','justif','2026-01-01','action','nouveau',1)""")
    conn.commit()
    n_after_fake = count_corroborating_sources(docA, [docA], conn)
    assert n_after_fake == 0, "le pool fictif ne doit jamais servir de corroboration"
    print("Cas 5 (pool fictif exclu de la corroboration) : OK")

    conn.close()
    os.remove(DB_TEST_PATH)
    print("\nTous les tests de corroboration sont passés.")


if __name__ == "__main__":
    run_tests()
