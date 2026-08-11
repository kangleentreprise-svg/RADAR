import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from connectors.brvm import parse_market_prices, parse_dividend_announcements, dividend_to_document

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def run_tests():
    with open(os.path.join(FIXTURES, "brvm_prices_sample.txt"), encoding="utf-8") as f:
        prices_text = f.read()
    prices = parse_market_prices(prices_text)

    assert len(prices) == 24, f"attendu 24 valeurs, obtenu {len(prices)}"
    orgt = next(p for p in prices if p["code"] == "ORGT")
    assert orgt["cours"] == 3680.0, orgt["cours"]
    assert orgt["variation_pct"] == -5.13, orgt["variation_pct"]
    unlc = next(p for p in prices if p["code"] == "UNLC")
    assert unlc["cours"] == 65000.0, unlc["cours"]  # prix à 5 chiffres avec séparateur de milliers
    print(f"Cours : {len(prices)} valeurs parsées correctement (ex: ORGT={orgt['cours']} FCFA, {orgt['variation_pct']}%)")

    with open(os.path.join(FIXTURES, "brvm_dividendes_sample.txt"), encoding="utf-8") as f:
        div_text = f.read()
    divs = parse_dividend_announcements(div_text)

    assert len(divs) == 4, f"attendu 4 annonces, obtenu {len(divs)}"
    sogb = next(d for d in divs if d["libelle"] == "SOGB")
    assert sogb["montant_fcfa_par_action"] == 570.0, sogb["montant_fcfa_par_action"]
    assert sogb["date_paiement_texte"] == "6 août 2026"

    servair = next(d for d in divs if "SERVAIR" in d["libelle"])
    assert servair["libelle"] == "SERVAIR ABIDJAN CI", servair["libelle"]
    assert servair["montant_fcfa_par_action"] == 124.0

    nsbc = next(d for d in divs if d["libelle"] == "NSBC")
    assert nsbc["montant_fcfa_par_action"] == 768.16, nsbc["montant_fcfa_par_action"]

    print(f"Dividendes : {len(divs)} annonces parsées correctement")

    doc = dividend_to_document(sogb)
    assert doc["source"] == "BRVM"
    assert doc["secteur_probable"] == "Finance"
    assert "SOGB" in doc["titre"]
    print("Conversion en document pour le moteur de croisement : OK")

    print("\nTous les tests BRVM sont passés.")


if __name__ == "__main__":
    run_tests()
