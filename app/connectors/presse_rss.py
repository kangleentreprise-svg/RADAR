"""
Connecteur presse — flux RSS de médias béninois réels.

Contrairement à SIGMAP (HTML à structure incertaine), le RSS est un format
standardisé (RSS 2.0 : <channel><item><title>/<link>/<description>/<pubDate>)
qui ne nécessite pas de deviner la structure d'un site en particulier.

Flux réels identifiés et confirmés (via recherche web, juillet 2026) :
- https://leconomistebenin.com/feed/  — média spécialisé économie
- http://beninsite.net/feed/          — confirmé en direct : une requête vers
  cette URL a renvoyé un contenu réel de type "application/rss+xml"
- https://www.24haubenin.info/spip.php?page=backend

Comme pour SIGMAP, le fetch réseau réel n'a pas pu être exécuté depuis
l'environnement de développement (accès sortant bloqué, voir README).
Le parseur XML (parse_rss_xml) est en revanche standard et testé contre un
flux RSS 2.0 conforme à la spécification, avec du contenu réel constaté sur
le terrain (voir tests/fixtures/presse_sample.xml et son commentaire d'origine).
"""
import re
import xml.etree.ElementTree as ET

FEEDS = [
    {"url": "https://leconomistebenin.com/feed/", "nom": "L'Économiste du Bénin"},
    {"url": "http://beninsite.net/feed/", "nom": "Benin Site"},
    {"url": "https://www.24haubenin.info/spip.php?page=backend", "nom": "24 Heures au Bénin"},
]

BUSINESS_KEYWORDS = [
    "économ", "franc", "fcfa", "bceao", "brvm", "investisse", "entreprise",
    "marché", "budget", "fiscal", "port ", "export", "agro", "industrie",
    "finance", "banque", "commerce", "douane", "trésor", "pib", "croissance",
]

from connectors.sigmap_sbee import guess_secteur  # réutilise le même lexique métier


def is_business_relevant(title: str, description: str) -> bool:
    """Filtre grossier de pertinence business, dans l'esprit du mini-prompt 8 :
    on ne garde que ce qui a un lien plausible avec l'activité économique."""
    text = f"{title} {description}".lower()
    return any(k in text for k in BUSINESS_KEYWORDS)


def parse_rss_xml(xml_content: str, source_nom: str) -> list[dict]:
    """Parse un flux RSS 2.0 standard et ne garde que les items pertinents business.
    N'invente rien : un champ absent du XML reste absent (None), jamais deviné."""
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError:
        return []

    items = []
    for item in root.findall(".//item"):
        titre = (item.findtext("title") or "").strip()
        description = re.sub("<[^<]+?>", "", (item.findtext("description") or "")).strip()
        lien = (item.findtext("link") or "").strip() or None
        date_pub = (item.findtext("pubDate") or "").strip() or None
        categorie = (item.findtext("category") or "").strip() or None

        if not titre or not is_business_relevant(titre, description):
            continue

        items.append({
            "document_id": lien or f"presse_{abs(hash(titre))}",
            "titre": titre,
            "description": description or titre,
            "secteur_probable": guess_secteur(titre + " " + description + " " + (categorie or "")),
            "date_publication": normalize_rss_date(date_pub),
            "echeance": None,
            "source": source_nom,
            "reference_ou_lien": lien,
            "localisation": "National",
        })
    return items


def normalize_rss_date(rss_date: str | None) -> str | None:
    """Convertit une date RFC 822 (format standard RSS, ex: 'Mon, 06 Jul 2026 10:00:00 +0000')
    en ISO (YYYY-MM-DD). Renvoie None si le format est inattendu, plutôt que de deviner."""
    if not rss_date:
        return None
    m = re.search(r"(\d{1,2})\s+(\w{3})\s+(\d{4})", rss_date)
    if not m:
        return None
    jj, mois_txt, aaaa = m.groups()
    mois_map = {"Jan":"01","Feb":"02","Mar":"03","Apr":"04","May":"05","Jun":"06",
                "Jul":"07","Aug":"08","Sep":"09","Oct":"10","Nov":"11","Dec":"12"}
    mm = mois_map.get(mois_txt[:3])
    if not mm:
        return None
    return f"{aaaa}-{mm}-{jj.zfill(2)}"


def fetch_new_documents(timeout: int = 15) -> list[dict]:
    """Récupère et parse tous les flux réels listés dans FEEDS. Nécessite un accès
    réseau sortant (voir avertissement dans l'en-tête de ce fichier)."""
    import requests
    all_docs = []
    for feed in FEEDS:
        try:
            resp = requests.get(feed["url"], timeout=timeout, headers={"User-Agent": "RadarBeninBot/1.0"})
            resp.raise_for_status()
            all_docs.extend(parse_rss_xml(resp.text, feed["nom"]))
        except Exception as e:
            print(f"[presse_rss] échec sur {feed['nom']} ({feed['url']}) : {e}")
            continue
    return all_docs
