import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "radar.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS opportunities (
    id TEXT PRIMARY KEY,
    titre TEXT NOT NULL,
    secteur TEXT NOT NULL,
    localisation TEXT NOT NULL,
    niveau_confiance TEXT NOT NULL CHECK(niveau_confiance IN ('confirme','corrobore','signal_faible')),
    echeance TEXT,
    description TEXT NOT NULL,
    justification_croisement TEXT NOT NULL,
    date_detection TEXT NOT NULL,
    action_suggeree TEXT NOT NULL,
    statut TEXT NOT NULL DEFAULT 'nouveau' CHECK(statut IN ('nouveau','mise_a_jour','archive')),
    doublon_de TEXT,
    is_active INTEGER NOT NULL DEFAULT 0,
    followed INTEGER NOT NULL DEFAULT 0,
    dismissed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id TEXT NOT NULL REFERENCES opportunities(id),
    nom TEXT NOT NULL,
    date_publication TEXT NOT NULL,
    reference_ou_lien TEXT,
    document_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS actualite_business (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fait TEXT NOT NULL,
    implication TEXT NOT NULL,
    date_scan TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS brvm_valeurs (
    code TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    cours REAL NOT NULL,
    variation_pct REAL NOT NULL,
    evenement_corporatif TEXT
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    texte TEXT NOT NULL,
    date_creation TEXT NOT NULL,
    lu INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    secteurs_preferes TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS scan_metadata (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    date_scan TEXT,
    nombre_documents_analyses INTEGER DEFAULT 0,
    anomalie_pipeline INTEGER DEFAULT 0,
    message_anomalie TEXT
);
"""

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = get_db()
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO profile (id, secteurs_preferes) VALUES (1, '[]')")
    conn.execute("INSERT OR IGNORE INTO scan_metadata (id, date_scan, nombre_documents_analyses) VALUES (1, datetime('now'), 184)")
    conn.commit()
    conn.close()
