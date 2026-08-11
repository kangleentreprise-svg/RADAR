# Radar — application web complète (Bénin)

Application unifiée : le front-end et l'API sont servis par le même serveur,
comme une vraie application en production. Plus de fichier séparé à gérer,
plus de configuration CORS à faire soi-même une fois déployé.

Stack : Python + Flask + SQLite (migration PostgreSQL possible, voir plus bas).

## Vérifié et fonctionnel dès maintenant

- Auto-initialisation : au premier démarrage, la base se crée et se peuple toute seule
  (aucune commande manuelle à lancer après déploiement)
- Le front-end est servi à la racine ("/"), l'API sur "/api/*", même origine —
  aucun problème de CORS en production
- Endpoints testés un par un : opportunités, secteurs, actualité, BRVM, scan, suivi,
  rejet, profil, alertes — tout répond correctement (vérifié par de vraies requêtes HTTP)

## Ce qu'il ne fait pas encore (à brancher toi-même)

- Pas de vrai scraping SIGMAP/BRVM/presse — le scan active des opportunités déjà en
  base (pool de démonstration), il ne va pas chercher de nouvelles données sur internet
- Pas d'envoi réel de SMS/email
- Pas d'authentification — une seule "session" globale pour la démo

## Lancer en local (pour tester avant de déployer)

```bash
pip install -r requirements.txt
cd app
python3 main.py
```

Ouvrir http://localhost:8000 dans un navigateur — l'app complète y est, front + back ensemble.

## Déployer en ligne avec une vraie URL publique

**Sur Render (recommandé, gratuit pour démarrer) :**

1. Mettre ce dossier dans un dépôt GitHub (créer un dépôt, y pousser tous ces fichiers)
2. Aller sur render.com → créer un compte → "New" → "Blueprint"
3. Connecter le dépôt GitHub — Render détecte automatiquement `render.yaml` et configure
   tout seul (build command, start command, port)
4. Cliquer "Apply" — le déploiement prend 2 à 3 minutes
5. Render fournit une URL publique du type `https://radar-benin.onrender.com` —
   ouvrir cette URL dans un navigateur, l'application complète y tourne, accessible
   depuis n'importe quel appareil avec internet, y compris un téléphone

**Sans render.yaml (déploiement manuel identique sur Render ou Railway) :**
- Build command : `pip install -r requirements.txt`
- Start command : `gunicorn --chdir app main:app --bind 0.0.0.0:$PORT`

## Limite importante à connaître : persistance des données

Sur le plan gratuit de Render, le disque peut être réinitialisé à chaque redéploiement —
la base SQLite repart alors de zéro (elle se re-peuple automatiquement, mais les données
saisies par les utilisateurs entre-temps seraient perdues). Pour une vraie mise en
production avec des utilisateurs réels, migrer vers une base PostgreSQL managée
(Render en propose une gratuite en complément) : remplacer `sqlite3.connect(...)` dans
`app/db.py` par une connexion `psycopg2`, adapter la syntaxe SQL (très proche), le reste
de l'API n'a pas besoin de changer.

## Brancher les vraies sources (SIGMAP, BRVM, presse)

Créer un dossier `app/connectors/` avec un fichier par source, chacun exposant une
fonction `fetch_new_documents() -> list[dict]` retournant des documents au format du
prompt technique JSON (id, source, date, texte, secteur, localisation). Appeler ces
fonctions depuis un scheduler (cron externe qui appelle `POST /api/scan/run`, ou
APScheduler intégré) plutôt que depuis une requête utilisateur directe. Voir la section
"Connexion aux sources réelles" du document de synthèse du projet pour le détail par
source (méthode recommandée, fréquence, points de vigilance légaux).

## Moteur de recherche intelligent

`GET /api/search?q=...` cherche dans toutes les données (opportunités, actualité, BRVM),
classe les résultats par pertinence, renvoie une synthèse et des suggestions cliquables
pour poursuivre la recherche. Par défaut, la synthèse est générée à partir des données
elles-mêmes (aucune IA générative, aucune invention).

**Pour activer une vraie synthèse par IA** (optionnel) : définir la variable d'environnement
`ANTHROPIC_API_KEY` sur ton serveur de déploiement (Render : Dashboard → Environment →
Add Environment Variable). Le modèle ne reçoit que les résultats déjà trouvés en base —
il reformule, il n'invente pas. Sans clé, l'app fonctionne normalement avec la synthèse
locale. Tu peux adapter `call_real_ai_synthesis()` dans `app/main.py` pour n'importe quel
fournisseur IA (OpenAI, Mistral...) en changeant l'URL et le format de la requête.

## Vrai moteur de détection (nouveau)

Contrairement à la version précédente (opportunités écrites à la main dans `seed.py`),
l'app contient maintenant un vrai pipeline de détection :

- `app/connectors/sigmap_sbee.py` — récupère et parse les vrais avis publiés sur
  https://marches-publics.sbee.bj/ (portail SIGMAP de la SBEE)
- `app/engine.py` — applique les règles de classification de confiance et de
  dédoublonnage sémantique définies dans les mini-prompts, insère les vraies
  opportunités en base
- `POST /api/scan/real` — déclenche ce vrai scan (à la différence de
  `POST /api/scan/run`, qui reste le scan de démonstration sur données fictives)

### Ce qui est vérifié, honnêtement

- **La logique d'extraction des champs** (titre, référence SIGMAP, dates, secteur,
  liens) est testée contre du vrai contenu récupéré sur le portail SBEE — voir
  `tests/test_sigmap_sbee.py` et `tests/fixtures/sbee_sample.txt`. Lancer
  `python3 tests/test_sigmap_sbee.py` le confirme.
- **Le moteur de croisement** (classification confirmé/corrobore/signal_faible,
  dédoublonnage, insertion en base, génération d'alertes) est testé de bout en
  bout avec ces mêmes documents réels — 4 avis authentiques insérés correctement,
  et un second passage détecte bien les 4 comme doublons plutôt que de les dupliquer.
- **Le fetch réseau en direct** (`fetch_new_documents()`) n'a pas pu être testé
  depuis cet environnement de développement, qui bloque tout accès réseau sortant
  (confirmé par l'en-tête `x-deny-reason: host_not_allowed` renvoyé par le proxy
  de sécurité de l'environnement, pas par le site lui-même). Cette fonction utilise
  des méthodes `requests`/`BeautifulSoup` standards ; elle doit fonctionner une fois
  déployée sur Render (accès internet complet), mais **le tout premier scan réel en
  production doit être vérifié** — si la structure HTML du site a changé depuis le
  06.07.2026 (date de récupération de la fixture), le découpage en blocs dans
  `fetch_new_documents()` est l'endroit à ajuster en priorité.

### Limite actuelle assumée

Un seul vrai connecteur est branché (SIGMAP/SBEE). Les connecteurs BRVM et presse,
dont l'architecture a été discutée dans le document de synthèse du projet, restent
à écrire sur le même modèle (fonctions `extract_fields()` testées + `fetch_new_documents()`
séparée). Le moteur (`engine.py`) est déjà prêt à recevoir des documents de n'importe
quelle source additionnelle sans modification.

## Corroboration réellement calculée (bug corrigé)

Dans la version précédente, `engine.py` appelait `classify_confidence(doc, corroborating_count=1)`
— une valeur **figée**, jamais recalculée. Concrètement, le niveau "corroboré" ne pouvait
jamais sortir des documents détectés par le vrai connecteur. C'est corrigé : `count_corroborating_sources()`
compare chaque document aux autres documents du même lot et aux opportunités réelles déjà
en base (jamais au pool de démonstration fictif, voir `tests/test_engine_corroboration.py`
qui le prouve explicitement), et compte les recoupements par mots-clés + secteur.

Limite honnête : avec un seul connecteur réel actif, une vraie corroboration inter-sources
reste rare en pratique tant qu'un deuxième connecteur (presse, par exemple) n'est pas branché
— mais le calcul est désormais correct et prêt à en profiter dès qu'une deuxième source existera.

## Deuxième connecteur réel : la presse (RSS)

`app/connectors/presse_rss.py` — flux RSS réels identifiés par recherche web :
L'Économiste du Bénin, Benin Site (confirmé en direct : une requête a renvoyé un
vrai contenu `application/rss+xml`), 24 Heures au Bénin. Le RSS est un format
standardisé (contrairement au HTML de SIGMAP), donc le parseur (`parse_rss_xml`)
n'a pas besoin de deviner une structure spécifique à un site — testé contre un
flux RSS 2.0 conforme, avec du contenu reformulé à partir de vraie actualité
économique béninoise récente (voir `tests/fixtures/presse_sample.xml` et son
commentaire d'en-tête, et `tests/test_presse_rss.py`).

**Pourquoi ce deuxième connecteur change tout** : avec une seule source, la
corroboration ne pouvait jamais se produire en pratique (une seule source =
jamais 2 recoupements). `POST /api/scan/real` combine maintenant SIGMAP et la
presse avant de passer au moteur — un avis SIGMAP et un article de presse qui
parlent du même sujet peuvent désormais faire remonter une opportunité en
"corroboré" plutôt qu'en "signal_faible".

Un filtre de pertinence business (`is_business_relevant`) écarte les articles
hors-sujet (faits divers, sport...) avant qu'ils n'entrent dans le moteur —
testé explicitement (voir le cas de l'article sur la faune dans la fixture).

## Troisième connecteur réel : BRVM (cours + dividendes)

`app/connectors/brvm.py` — deux structures réelles trouvées sur brvm.org :
- la liste des cours de toutes les valeurs (`/fr/cours-actions/0`), qui met à
  jour directement la table `brvm_valeurs` (données de marché, pas des
  "opportunités" au sens du moteur — cohérent avec la règle du module BRVM :
  suivi factuel, jamais de prédiction)
- le bandeau d'annonces de dividendes de la page d'accueil, qui devient des
  documents envoyés au moteur de croisement (source "BRVM" = officielle,
  donc classée "confirmé" automatiquement, comme prévu au mini-prompt 4)

Les deux parseurs sont testés contre du contenu réellement observé sur le site
(voir `tests/fixtures/brvm_prices_sample.txt`, `brvm_dividendes_sample.txt` et
`tests/test_brvm.py`) — y compris un cas piège réel : une annonce de dividende
où le libellé est un nom de société complet ("SERVAIR ABIDJAN CI") plutôt qu'un
code ticker à 3-5 lettres comme les autres, correctement gérée sans casser le
parseur.

`POST /api/scan/real` combine désormais les **trois** connecteurs (SIGMAP,
presse, BRVM) avant de passer par le moteur — la corroboration peut donc
désormais se produire entre n'importe quelle paire des trois sources.

## Déclenchement automatique des scans

Deux options, toutes les deux implémentées :

1. **Cron externe (recommandé en production)** — configurer un job planifié (le "Cron Job"
   de Render, ou cron-job.org) qui appelle `POST https://ton-app.onrender.com/api/scan/real`
   toutes les X heures. Le plus simple et le plus fiable, sans risque de doublon.
2. **Planificateur intégré** — activable avec la variable d'environnement `ENABLE_SCHEDULER=true`
   (et `SCAN_INTERVAL_MINUTES`, 360 par défaut = 6h). Attention : avec plusieurs workers
   gunicorn, chaque worker démarrerait son propre planificateur — à réserver à un déploiement
   `gunicorn -w 1`. Testé en local : le scan se déclenche bien à l'intervalle configuré.



| Méthode | Route | Rôle |
|---|---|---|
| GET | `/` | Sert l'application (front-end) |
| GET | `/api/health` | Vérifier que le serveur tourne |
| GET | `/api/sectors` | Liste complète des secteurs couverts |
| GET | `/api/search?q=...` | Recherche unifiée avec synthèse et suggestions cliquables |
| GET | `/api/opportunities?secteur=...&q=...` | Liste des opportunités actives, filtrable |
| GET | `/api/opportunities/<id>` | Détail d'une opportunité |
| POST | `/api/opportunities/<id>/follow` | Basculer le suivi |
| POST | `/api/opportunities/<id>/dismiss` | Marquer comme non pertinente |
| GET | `/api/opportunities/followed` | Opportunités suivies |
| POST | `/api/scan/real` | Déclencher un vrai scan (SIGMAP + presse + BRVM, moteur de croisement) |
| POST | `/api/scan/run` | Déclencher un scan de démonstration (données fictives) |
| GET | `/api/news` | Actualité business du jour |
| GET | `/api/brvm` | Valeurs BRVM + disclaimer |
| GET | `/api/alerts` | Alertes générées |
| POST | `/api/alerts/read` | Marquer les alertes comme lues |
| GET | `/api/profile` | Lire les secteurs préférés |
| POST | `/api/profile` | Définir les secteurs préférés |
