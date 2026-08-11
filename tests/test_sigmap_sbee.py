"""
Valide extract_fields() contre du contenu RÉEL récupéré sur https://marches-publics.sbee.bj/
(fixture figée dans tests/fixtures/sbee_sample.txt, récupérée le 06.07.2026).

Ce test ne vérifie pas le fetch réseau (impossible depuis cet environnement de dev),
seulement la logique d'extraction des champs à partir d'un texte d'avis réel.
"""
import sys, os, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from connectors.sigmap_sbee import extract_fields

FIXTURE_PATH = os.path.join(os.path.dirname(__file__), "fixtures", "sbee_sample.txt")


def split_fixture_into_blocks(raw_markdown: str):
    """Découpe la fixture markdown en blocs, un par avis, et extrait les
    (texte_lien, href) présents dans chaque bloc — équivalent de ce que
    soup.find_all('a') donnerait en production."""
    chunks = re.split(r"(?=### \[)", raw_markdown)
    blocks = []
    for chunk in chunks:
        if not chunk.strip() or not chunk.lstrip().startswith("### ["):
            continue
        links = re.findall(r"\[([^\]]+)\]\((https?://[^\)]+)\)", chunk)
        blocks.append((chunk, links))
    return blocks


def run_tests():
    with open(FIXTURE_PATH, encoding="utf-8") as f:
        raw = f.read()

    blocks = split_fixture_into_blocks(raw)
    assert len(blocks) == 4, f"Attendu 4 avis dans la fixture, trouvé {len(blocks)}"

    results = [extract_fields(block, links) for block, links in blocks]

    # --- Vérifications sur le 1er avis (transformateurs de courant) ---
    r0 = results[0]
    assert r0["document_id"] == "F_DCC_117896", r0["document_id"]
    assert "transformateurs" in r0["titre"].lower()
    assert r0["date_publication"] == "2026-07-09", r0["date_publication"]
    assert r0["echeance"] == "2026-08-11", r0["echeance"]
    assert r0["secteur_probable"] == "Énergie", r0["secteur_probable"]
    assert r0["reference_ou_lien"] and r0["reference_ou_lien"].endswith(".pdf")

    # --- Vérifications sur le 2e avis (licence antivirus → échéance "Ultérieure" = None) ---
    r1 = results[1]
    assert r1["document_id"] == "F_DSI_117764", r1["document_id"]
    assert r1["echeance"] is None, "Ultérieure doit donner None, pas une fausse date"
    assert r1["secteur_probable"] == "Numérique", r1["secteur_probable"]

    # --- Vérifications sur le 4e avis (Réf. SIGMAP avec espace après le point) ---
    r3 = results[3]
    assert r3["document_id"] == "F_DT_107742", r3["document_id"]
    assert r3["date_publication"] == "2025-07-24", r3["date_publication"]

    for i, r in enumerate(results):
        print(f"Avis {i+1}: {r['titre'][:60]}... | {r['document_id']} | {r['secteur_probable']} | pub={r['date_publication']} | échéance={r['echeance']}")

    print("\nTous les tests sont passés : le parseur extrait correctement les champs réels.")


if __name__ == "__main__":
    run_tests()
