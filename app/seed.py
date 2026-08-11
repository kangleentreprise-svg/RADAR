"""
Peuple la base avec le pool de données fictif utilisé pour la démonstration.
Les 6 premières opportunités sont actives dès le départ (is_active=1),
les 6 suivantes sont en réserve et apparaissent au fil des scans simulés.
"""
from db import get_db, init_db
from datetime import datetime

POOL = [
    dict(id="opp01", titre="Vide d'offre en maintenance solaire — Atacora", secteur="Énergie",
         localisation="Atacora", niveau_confiance="corrobore", echeance=None,
         description="Mini-réseaux solaires déployés sans prestataire de maintenance identifié dans les documents disponibles.",
         justification_croisement="Rapport Banque mondiale du 12.05.2026 mentionnant le déploiement, recoupé avec un article de presse locale du 20.06.2026 rapportant des pannes non résolues.",
         action_suggeree="Contacter le maître d'ouvrage du programme pour connaître les modalités de sous-traitance de la maintenance.",
         sources=[("Banque mondiale","2026-05-12",None,"doc_bm_00931"),("La Nation","2026-06-20",None,"doc_presse_04410")],
         active=True),
    dict(id="opp02", titre="Appel d'offres voirie communale — Cotonou", secteur="BTP",
         localisation="Cotonou", niveau_confiance="confirme", echeance="2026-07-22",
         description="Avis publié sur SIGMAP pour la réfection de voirie dans le 6e arrondissement.",
         justification_croisement="Avis officiel SIGMAP n°F_DPAL_117771, publié le 01.07.2026.",
         action_suggeree="Télécharger le dossier d'appel d'offres complet sur SIGMAP avant la date limite.",
         sources=[("SIGMAP","2026-07-01",None,"doc_sigmap_117771")],
         active=True),
    dict(id="opp03", titre="Fenêtre fiscale transformation agro-alimentaire", secteur="Agro-industrie",
         localisation="National", niveau_confiance="confirme", echeance="2026-12-31",
         description="Exonération partielle annoncée pour les unités de transformation créées avant fin d'année.",
         justification_croisement="Communiqué officiel du Conseil des ministres du 01.07.2026.",
         action_suggeree="Consulter un conseiller fiscal pour cadrer le montage avant la date limite.",
         sources=[("Conseil des ministres","2026-07-01",None,"doc_gouv_01288")],
         active=True),
    dict(id="opp04", titre="Demande de connectivité rurale — Collines", secteur="Numérique",
         localisation="Collines", niveau_confiance="signal_faible", echeance=None,
         description="Une seule source évoque un besoin non couvert de connexion internet pour des coopératives locales.",
         justification_croisement="Signalement communautaire unique, non corroboré à ce jour.",
         action_suggeree="Vérifier la réalité du besoin par un contact direct avant tout investissement.",
         sources=[("Signalement communautaire","2026-06-28",None,"doc_comm_00042")],
         active=True),
    dict(id="opp05", titre="Vide de dépôts pharmaceutiques — périphérie Porto-Novo", secteur="Santé",
         localisation="Porto-Novo", niveau_confiance="corrobore", echeance=None,
         description="Rapport sanitaire et article de presse convergent sur un déficit d'approvisionnement en zone périurbaine.",
         justification_croisement="Rapport sanitaire régional du 15.06.2026 recoupé avec Banouto du 22.06.2026.",
         action_suggeree="Cartographier les officines existantes et vérifier les conditions réglementaires d'ouverture.",
         sources=[("Rapport sanitaire régional","2026-06-15",None,"doc_sante_00877"),("Banouto","2026-06-22",None,"doc_presse_04521")],
         active=True),
    dict(id="opp06", titre="Programme diaspora pour l'artisanat local", secteur="Informel",
         localisation="National", niveau_confiance="corrobore", echeance=None,
         description="Communiqué consulaire et association d'artisans confirment un futur mécanisme de cofinancement.",
         justification_croisement="Communiqué consulaire du 18.06.2026 recoupé avec l'association des artisans du Bénin du 25.06.2026.",
         action_suggeree="Contacter l'association d'artisans mentionnée pour connaître le calendrier précis.",
         sources=[("Communiqué consulaire","2026-06-18",None,"doc_consulat_00013"),("Association des artisans du Bénin","2026-06-25",None,"doc_assoc_00291")],
         active=True),
    dict(id="opp07", titre="Besoin logistique lié à l'extension du port de Cotonou", secteur="Transport",
         localisation="Cotonou", niveau_confiance="corrobore", echeance=None,
         description="La phase 2 du port confirmée entraîne un besoin de transport et de stockage intermédiaire encore non couvert.",
         justification_croisement="Communiqué du Port Autonome de Cotonou du 28.06.2026 recoupé avec 24h au Bénin du 30.06.2026.",
         action_suggeree="Étudier le plan d'extension publié par le Port Autonome de Cotonou.",
         sources=[("Port Autonome de Cotonou","2026-06-28",None,"doc_pac_00456"),("24h au Bénin","2026-06-30",None,"doc_presse_04588")],
         active=False),
    dict(id="opp08", titre="Stabilité du crédit — fenêtre de financement PME", secteur="Finance",
         localisation="National", niveau_confiance="confirme", echeance=None,
         description="Le maintien du taux directeur BCEAO maintient des conditions de crédit stables pour les plans d'investissement PME.",
         justification_croisement="Communiqué officiel de la BCEAO du 02.07.2026.",
         action_suggeree="Préparer un dossier de financement solide pendant la période de taux stable.",
         sources=[("BCEAO","2026-07-02",None,"doc_bceao_00120")],
         active=False),
    dict(id="opp09", titre="Vide d'hébergement structuré — route des pêches", secteur="Tourisme",
         localisation="Cotonou", niveau_confiance="signal_faible", echeance=None,
         description="Le développement de la route des pêches à Cotonou ne mentionne aucune offre d'hébergement touristique associée.",
         justification_croisement="Dossier d'aménagement SImAU, source unique non corroborée.",
         action_suggeree="Visiter la zone pour évaluer le potentiel réel avant tout engagement.",
         sources=[("SImAU","2026-05-30",None,"doc_simau_00071")],
         active=False),
    dict(id="opp10", titre="Appel à projets formation professionnelle — PNUD", secteur="Éducation",
         localisation="National", niveau_confiance="corrobore", echeance=None,
         description="Un appel à projets pour la formation professionnelle des jeunes est en préparation selon un rapport PNUD.",
         justification_croisement="Rapport PNUD Bénin du 24.06.2026 recoupé avec La Nation du 29.06.2026.",
         action_suggeree="Suivre le portail du PNUD Bénin pour la publication officielle de l'appel.",
         sources=[("PNUD Bénin","2026-06-24",None,"doc_pnud_00309"),("La Nation","2026-06-29",None,"doc_presse_04602")],
         active=False),
    dict(id="opp11", titre="Nouveau texte sur la dématérialisation des actes communaux", secteur="Services publics",
         localisation="National", niveau_confiance="signal_faible", echeance=None,
         description="Un projet de texte prévoit la dématérialisation progressive des actes d'état civil dans plusieurs communes pilotes.",
         justification_croisement="Note interne relayée par la presse, source unique non confirmée.",
         action_suggeree="Suivre l'évolution du texte au Journal Officiel avant de préparer une offre.",
         sources=[("Presse (source unique)","2026-07-01",None,"doc_presse_04619")],
         active=False),
    dict(id="opp12", titre="Étude géologique régionale relancée — Nord Bénin", secteur="Industries extractives",
         localisation="Nord Bénin", niveau_confiance="corrobore", echeance=None,
         description="Une étude géologique régionale financée par un bailleur est relancée après plusieurs années de pause.",
         justification_croisement="Rapport BAD du 10.06.2026 recoupé avec Fraternité du 26.06.2026.",
         action_suggeree="Identifier le bailleur et le cabinet en charge pour explorer la sous-traitance locale.",
         sources=[("BAD","2026-06-10",None,"doc_bad_00654"),("Fraternité","2026-06-26",None,"doc_presse_04490")],
         active=False),
]

NEWS = [
    ("Nouveau régime fiscal pour les PME agro-industrielles annoncé au conseil des ministres.",
     "Fenêtre d'exonération partielle à anticiper pour tout projet de transformation lancé avant fin d'année."),
    ("Extension du port de Cotonou confirmée en phase 2.",
     "Demande logistique et transport à prévoir dans les 12 à 18 mois."),
    ("La BCEAO maintient son taux directeur ce trimestre.",
     "Coût du crédit stable, pas de changement pour les plans de financement en cours."),
]

BRVM = [
    ("SNTS", "Sonatel", 15400.0, 1.8, None),
    ("BOAB", "Bank of Africa Bénin", 8780.0, -0.9, None),
    ("SVAC", "Servair Côte d'Ivoire", 0.0, 0.0, "Dividende 124 FCFA/action, paiement le 30 septembre 2026"),
]

def run():
    init_db()
    conn = get_db()
    now = datetime.utcnow().isoformat()

    for o in POOL:
        conn.execute("""
            INSERT OR IGNORE INTO opportunities
            (id, titre, secteur, localisation, niveau_confiance, echeance, description,
             justification_croisement, date_detection, action_suggeree, statut, is_active)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (o["id"], o["titre"], o["secteur"], o["localisation"], o["niveau_confiance"],
              o["echeance"], o["description"], o["justification_croisement"], now,
              o["action_suggeree"], "nouveau", 1 if o["active"] else 0))
        for nom, date_pub, ref, doc_id in o["sources"]:
            conn.execute("""
                INSERT INTO sources (opportunity_id, nom, date_publication, reference_ou_lien, document_id)
                VALUES (?,?,?,?,?)
            """, (o["id"], nom, date_pub, ref, doc_id))

    for fait, impl in NEWS:
        conn.execute("INSERT INTO actualite_business (fait, implication, date_scan) VALUES (?,?,?)", (fait, impl, now))

    for code, nom, cours, var, evt in BRVM:
        conn.execute("""
            INSERT OR REPLACE INTO brvm_valeurs (code, nom, cours, variation_pct, evenement_corporatif)
            VALUES (?,?,?,?,?)
        """, (code, nom, cours, var, evt))

    conn.commit()
    conn.close()
    print("Base initialisée avec", len(POOL), "opportunités (6 actives, 6 en réserve pour les scans).")

if __name__ == "__main__":
    run()
