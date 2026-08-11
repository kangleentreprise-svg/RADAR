"""
Connecteur BRVM — complète les deux connecteurs existants (SIGMAP, presse).

Deux structures RÉELLES identifiées sur https://www.brvm.org/ (recherche web,
août 2026) :

1. La liste des cours ("Actions > Toutes", brvm.org/fr/cours-actions/0) : une
   séquence répétée "CODE PRIX VARIATION%", ex. "SAFC 5 750 -4,17% SCRC 1 480 -1,69%"
2. Le bandeau d'annonces de dividendes sur la page d'accueil : une séquence
   "LIBELLÉ : Paiement de dividendes le DATE, MONTANT FCFA par action"

Comme pour les deux autres connecteurs, le fetch réseau réel n'a pas pu être
exécuté depuis l'environnement de développement (voir README). Les deux
parseurs sont testés contre du texte réellement observé sur le site (voir
tests/fixtures/brvm_sample.txt et tests/test_brvm.py).
"""
import re


def parse_market_prices(text: str) -> list[dict]:
    """Parse la séquence 'CODE PRIX VARIATION%' répétée. N'invente aucune valeur :
    si le format d'une entrée ne correspond pas exactement, elle est ignorée
    plutôt que devinée."""
    results = []
    for m in re.finditer(r"([A-Z]{3,5})\s+(\d{1,3}(?:\s\d{3})*)\s+(-?\d+,\d+)%", text):
        code, prix_txt, var_txt = m.groups()
        prix = float(prix_txt.replace(" ", "").replace(",", "."))
        variation = float(var_txt.replace(",", "."))
        results.append({"code": code, "cours": prix, "variation_pct": variation})
    return results


def parse_dividend_announcements(text: str) -> list[dict]:
    """Parse le bandeau d'annonces de dividendes. Le libellé peut être un code
    ticker (SOGB) ou un nom de société complet (SERVAIR ABIDJAN CI) — on ne
    présuppose pas un format strict de 3-5 lettres pour rester fidèle au réel."""
    results = []
    pattern = re.compile(
        r"([A-ZÀ-Ü][A-ZÀ-Ü \-']{1,40})\s*:\s*Paiement de dividendes le ([^,]+),\s*([\d\s,\.]+)\s*FCFA par action"
    )
    for m in pattern.finditer(text):
        libelle, date_txt, montant_txt = m.groups()
        montant = montant_txt.strip().replace(" ", "").replace(",", ".")
        try:
            montant_val = float(montant)
        except ValueError:
            montant_val = None
        results.append({
            "libelle": libelle.strip(),
            "date_paiement_texte": date_txt.strip(),
            "montant_fcfa_par_action": montant_val,
            "texte": f"Paiement de dividendes le {date_txt.strip()}, {montant_txt.strip()} FCFA par action",
        })
    return results


def dividend_to_document(announcement: dict) -> dict:
    """Convertit une annonce de dividende au format document attendu par le
    moteur de croisement (engine.ingest_documents) — source BRVM = officielle,
    donc 'confirme' automatiquement (règle du mini-prompt 4)."""
    return {
        "document_id": f"brvm_div_{announcement['libelle']}_{announcement['date_paiement_texte']}".replace(" ", "_"),
        "titre": f"Dividende {announcement['libelle']} — {announcement['date_paiement_texte']}",
        "description": announcement["texte"],
        "secteur_probable": "Finance",
        "date_publication": None,
        "echeance": None,
        "source": "BRVM",
        "reference_ou_lien": "https://www.brvm.org/",
        "localisation": "Régional (UEMOA)",
    }


def fetch_and_sync(conn) -> dict:
    """
    Récupère les vraies données BRVM et :
    1. met à jour la table brvm_valeurs avec les cours réels
    2. renvoie les annonces de dividendes comme documents pour le moteur de
       croisement (elles peuvent aussi bien devenir une fiche "opportunité"
       qu'un signal recoupé avec un article de presse sur la même société)

    Nécessite un accès réseau sortant (non testable depuis cet environnement,
    voir README).
    """
    import requests

    prices_updated, dividend_documents = [], []

    try:
        resp = requests.get("https://www.brvm.org/fr/cours-actions/0", timeout=15,
                             headers={"User-Agent": "RadarBeninBot/1.0"})
        resp.raise_for_status()
        prices = parse_market_prices(resp.text)
        for p in prices:
            conn.execute("""
                INSERT INTO brvm_valeurs (code, nom, cours, variation_pct, evenement_corporatif)
                VALUES (?,?,?,?,NULL)
                ON CONFLICT(code) DO UPDATE SET cours=excluded.cours, variation_pct=excluded.variation_pct
            """, (p["code"], p["code"], p["cours"], p["variation_pct"]))
        prices_updated = prices
    except Exception as e:
        print(f"[brvm] échec récupération des cours : {e}")

    try:
        resp = requests.get("https://www.brvm.org/", timeout=15,
                             headers={"User-Agent": "RadarBeninBot/1.0"})
        resp.raise_for_status()
        announcements = parse_dividend_announcements(resp.text)
        dividend_documents = [dividend_to_document(a) for a in announcements]
    except Exception as e:
        print(f"[brvm] échec récupération des annonces de dividendes : {e}")

    conn.commit()
    return {"prices_updated": len(prices_updated), "dividend_documents": dividend_documents}
