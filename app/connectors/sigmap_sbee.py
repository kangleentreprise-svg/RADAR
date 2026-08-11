"""
Connecteur SIGMAP/SBEE — extraction de champs à partir du texte réel d'un avis.

Ce module sépare volontairement deux responsabilités :
1. extract_fields(block_text) : extrait les champs d'un bloc de texte représentant
   UN avis. Ces fonctions sont testées ci-dessous contre du vrai contenu récupéré
   sur https://marches-publics.sbee.bj/ (voir tests/fixtures/sbee_sample.txt).
2. fetch_new_documents() : télécharge la vraie page et découpe les avis avant
   d'appeler extract_fields(). Cette partie nécessite un accès réseau sortant —
   elle n'a pas pu être testée depuis l'environnement de développement (voir README),
   mais utilise des méthodes BeautifulSoup standards et documentées.
"""
import re
import unicodedata


def normalize(text: str) -> str:
    """Nettoie le texte (espaces multiples, retours à la ligne) sans altérer le contenu."""
    text = text.replace("\r", "")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def extract_label_value(block_text: str, label: str) -> str | None:
    """Extrait la valeur qui suit une étiquette connue (ex: 'Date de publication'),
    que l'étiquette soit entourée de markdown (**Label**) ou en texte brut."""
    pattern = re.compile(
        r"\*{0,2}" + re.escape(label) + r"\*{0,2}\s*\n+\s*(.+)",
        re.IGNORECASE,
    )
    m = pattern.search(block_text)
    return m.group(1).strip() if m else None


def extract_sigmap_ref(block_text: str) -> str | None:
    m = re.search(r"R[ée]f\.?\s*SIGMAP\s*:?\s*([A-Za-z_0-9]+)", block_text, re.IGNORECASE)
    return m.group(1) if m else None


def extract_title(block_text: str) -> str | None:
    """Le titre est soit un lien markdown '[Titre](...)', soit la première ligne non vide."""
    m = re.search(r"\[([^\]]+)\]\(", block_text)
    if m:
        return m.group(1).strip()
    lines = [l.strip() for l in block_text.split("\n") if l.strip()]
    return lines[0] if lines else None


def extract_description(block_text: str) -> str | None:
    """La description est la ligne contenant le numéro d'avis (DC/DAO/AOON n°...)."""
    m = re.search(r"([A-Z]{2,6}\s*n°[^\n]+(?:\n[^\n]+)?)", block_text)
    if m:
        desc = m.group(1)
        desc = re.split(r"R[ée]f\.?\s*SIGMAP", desc)[0]
        return normalize(desc).rstrip("_. ")
    return None


def extract_date(block_text: str, label: str) -> str | None:
    """Renvoie la date au format ISO (YYYY-MM-DD) ou None si 'Ultérieure'/absente."""
    raw = extract_label_value(block_text, label)
    if not raw or "ultérieur" in raw.lower() or "non défini" in raw.lower():
        return None
    m = re.search(r"(\d{2})-(\d{2})-(\d{4})", raw)
    if m:
        jj, mm, aaaa = m.groups()
        return f"{aaaa}-{mm}-{jj}"
    return None


def extract_link(block_text_html_links: list[tuple[str, str]], label_contains: str) -> str | None:
    """block_text_html_links : liste de (texte_du_lien, href) trouvés dans ce bloc."""
    for text, href in block_text_html_links:
        if label_contains.lower() in text.lower():
            return href
    return None


SECTOR_KEYWORDS = {
    "Énergie": ["électri", "transformateur", "sbee", "solaire", "énergie"],
    "Numérique": ["informatique", "licence", "logiciel", "antivirus", "réseau informatique", "dsi"],
    "BTP": ["travaux", "construction", "réhabilitation", "bâtiment", "voirie"],
    "Santé": ["médicament", "pharmac", "hôpital", "sanitaire"],
    "Transport": ["véhicule", "transport", "logistique", "port ", "portuaire", "port autonome"],
    "Finance": ["trésor", "bceao", "brvm", "obligataire", "banque", "crédit", "fiscal", "budget", "bourse"],
    "Agro-industrie": ["coton", "soja", "anacarde", "agro", "agricole", "export"],
}


def guess_secteur(text: str, fallback_source_hint: str | None = None) -> str:
    text_low = text.lower()
    for secteur, keywords in SECTOR_KEYWORDS.items():
        if any(k in text_low for k in keywords):
            return secteur
    return fallback_source_hint or "Services publics"


def fetch_new_documents(url: str = "https://marches-publics.sbee.bj/", timeout: int = 15) -> list[dict]:
    """
    Récupère et parse les avis réellement publiés sur le portail SBEE (une entité SIGMAP).
    Nécessite un accès réseau sortant — n'a pas pu être exécuté depuis l'environnement de
    développement (voir README, section "Limites vérifiées honnêtement"). La logique
    d'extraction des champs (extract_fields, ci-dessus) est en revanche testée et validée
    contre du vrai contenu (voir tests/test_sigmap_sbee.py).

    Si la structure de la page change, c'est cette fonction qu'il faut ajuster en priorité —
    en particulier le découpage en blocs, qui suppose un bloc par lien "Demander le dossier".
    """
    import requests
    from bs4 import BeautifulSoup

    resp = requests.get(url, timeout=timeout, headers={"User-Agent": "RadarBeninBot/1.0"})
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    full_text = soup.get_text("\n")
    all_links = [(a.get_text(strip=True), a.get("href")) for a in soup.find_all("a") if a.get("href")]
    relevant_links = [(t, h) for t, h in all_links if "avis" in t.lower() or "dossier" in t.lower()]

    # Découpe en blocs : chaque bloc se termine juste après "Demander le dossier"
    parts = re.split(r"(?<=Demander le dossier)", full_text)

    docs = []
    link_cursor = 0
    for part in parts:
        if "SIGMAP" not in part and "Réf" not in part:
            continue
        block_links = relevant_links[link_cursor:link_cursor + 2]
        link_cursor += len(block_links)
        fields = extract_fields(part, block_links)
        if fields.get("titre"):
            docs.append(fields)
    return docs

def extract_fields(block_text: str, links_in_block: list[tuple[str, str]] | None = None,
                    source_name: str = "SIGMAP/SBEE") -> dict:
    """Extrait tous les champs d'un bloc de texte représentant un avis unique.
    Retourne un dict au format attendu par le moteur de croisement (voir engine.py)."""
    links_in_block = links_in_block or []
    titre = extract_title(block_text)
    description = extract_description(block_text) or titre
    sigmap_ref = extract_sigmap_ref(block_text)
    type_marche = extract_label_value(block_text, "Type de marché")
    date_publication = extract_date(block_text, "Date de publication")
    date_limite = extract_date(block_text, "Date limite de dépôt")
    lien_avis = extract_link(links_in_block, "Télécharger l'avis") or extract_link(links_in_block, "avis")
    lien_dossier = extract_link(links_in_block, "Demander le dossier")

    return {
        "document_id": sigmap_ref or f"sbee_{abs(hash(titre))}",
        "titre": titre,
        "description": description,
        "type_marche": type_marche,
        "secteur_probable": guess_secteur((titre or "") + " " + (type_marche or "")),
        "date_publication": date_publication,
        "echeance": date_limite,
        "source": source_name,
        "reference_ou_lien": lien_avis or lien_dossier,
        "localisation": "National",
    }
