import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from connectors.presse_rss import parse_rss_xml

FIXTURE_PATH = os.path.join(os.path.dirname(__file__), "fixtures", "presse_sample.xml")


def run_tests():
    with open(FIXTURE_PATH, encoding="utf-8") as f:
        xml_content = f.read()

    docs = parse_rss_xml(xml_content, "Flux de test")

    # 5 items dans le flux, mais 1 seul non pertinent business (le félin) -> 4 attendus
    assert len(docs) == 4, f"attendu 4 documents pertinents, obtenu {len(docs)}"
    titres = [d["titre"] for d in docs]
    assert not any("félin" in t.lower() for t in titres), "l'article non pertinent n'a pas été filtré"

    # Vérifie la conversion de date RFC 822 -> ISO
    port_doc = next(d for d in docs if "Port de Cotonou" in d["titre"])
    assert port_doc["date_publication"] == "2026-06-11", port_doc["date_publication"]
    assert port_doc["secteur_probable"] == "Transport", port_doc["secteur_probable"]

    tresor_doc = next(d for d in docs if "Trésor public" in d["titre"])
    assert tresor_doc["secteur_probable"] == "Finance", tresor_doc["secteur_probable"]

    export_doc = next(d for d in docs if "Exportations" in d["titre"])
    assert export_doc["secteur_probable"] == "Agro-industrie", export_doc["secteur_probable"]

    brvm_doc = next(d for d in docs if "BRVM" in d["titre"])
    assert brvm_doc["date_publication"] == "2026-01-30", brvm_doc["date_publication"]
    assert brvm_doc["reference_ou_lien"] == "https://beninsite.net/brvm-cotation-emprunts-benin"

    for d in docs:
        print(f"- {d['titre'][:55]}... | {d['secteur_probable']} | {d['date_publication']} | {d['source']}")

    print("\nTous les tests du connecteur presse sont passés.")


if __name__ == "__main__":
    run_tests()
