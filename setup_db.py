#!/usr/bin/env python3
"""
Script d'initialisation complète de la base de données MTG Commander
Crée la base, les tables, et importe des données de test
"""

import psycopg2
import os
import getpass
from typing import List, Dict, Any

def get_db_password():
    """Obtenir le mot de passe PostgreSQL"""
    password = os.getenv('DB_PASSWORD')
    if not password:
        password = getpass.getpass("Mot de passe PostgreSQL: ")
    return password

def test_connection(password: str) -> bool:
    """Tester la connexion PostgreSQL"""
    try:
        conn = psycopg2.connect(
            host='localhost',
            port=5432,
            user='postgres',
            password=password,
            database='postgres'
        )
        conn.close()
        print("✓ Connexion PostgreSQL réussie")
        return True
    except Exception as e:
        print(f"✗ Erreur de connexion: {e}")
        return False

def create_mtg_database(password: str) -> bool:
    """Créer la base de données mtg_commander"""
    try:
        conn = psycopg2.connect(
            host='localhost',
            port=5432,
            user='postgres',
            password=password,
            database='postgres'
        )
        conn.autocommit = True
        cursor = conn.cursor()
        
        # Vérifier si la base existe déjà
        cursor.execute("SELECT 1 FROM pg_database WHERE datname = 'mtg_commander'")
        if cursor.fetchone():
            print("ℹ Base de données 'mtg_commander' existe déjà")
        else:
            cursor.execute("CREATE DATABASE mtg_commander")
            print("✓ Base de données 'mtg_commander' créée")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"✗ Erreur création base: {e}")
        return False

def setup_pgvector(password: str) -> bool:
    """Installer l'extension pgvector"""
    try:
        conn = psycopg2.connect(
            host='localhost',
            port=5432,
            user='postgres',
            password=password,
            database='mtg_commander'
        )
        cursor = conn.cursor()
        
        # Vérifier si pgvector est déjà installé
        cursor.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        if cursor.fetchone():
            print("ℹ Extension pgvector déjà installée")
        else:
            cursor.execute("CREATE EXTENSION vector")
            print("✓ Extension pgvector installée")
        
        conn.commit()
        conn.close()
        return True
        
    except Exception as e:
        print(f"✗ Erreur pgvector: {e}")
        print("  Note: pgvector doit être installé sur le système")
        return False

def create_tables(password: str) -> bool:
    """Créer les tables nécessaires"""
    try:
        conn = psycopg2.connect(
            host='localhost',
            port=5432,
            user='postgres',
            password=password,
            database='mtg_commander'
        )
        cursor = conn.cursor()
        
        # Table des cartes MTG
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cards (
                id SERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                mana_cost VARCHAR(50),
                cmc INTEGER,
                type_line TEXT,
                oracle_text TEXT,
                colors VARCHAR(10),
                color_identity VARCHAR(10),
                power VARCHAR(10),
                toughness VARCHAR(10),
                loyalty VARCHAR(10),
                rarity VARCHAR(20),
                set_code VARCHAR(10),
                collector_number VARCHAR(10),
                price_usd DECIMAL(10,2),
                is_commander BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Table des embeddings vectoriels
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS card_embeddings (
                card_id INTEGER REFERENCES cards(id) ON DELETE CASCADE,
                embedding vector(384),
                embedding_model VARCHAR(50) DEFAULT 'nomic-embed-text',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (card_id)
            )
        """)
        
        # Table des synergies EDHREC
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS edhrec_synergies (
                commander_id INTEGER REFERENCES cards(id),
                synergy_card_id INTEGER REFERENCES cards(id),
                synergy_score DECIMAL(3,1),
                inclusion_rate DECIMAL(5,2),
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (commander_id, synergy_card_id)
            )
        """)
        
        # Index pour les recherches
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_cards_name ON cards(name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_cards_commander ON cards(is_commander)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_cards_colors ON cards(color_identity)")
        
        conn.commit()
        print("✓ Tables créées avec succès")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"✗ Erreur création tables: {e}")
        return False

def insert_sample_data(password: str) -> bool:
    """Insérer des données de test"""
    try:
        conn = psycopg2.connect(
            host='localhost',
            port=5432,
            user='postgres',
            password=password,
            database='mtg_commander'
        )
        cursor = conn.cursor()
        
        # Données de test pour les commandants populaires
        sample_cards = [
            # Atraxa, Praetors' Voice
            ("Atraxa, Praetors' Voice", "{G}{W}{U}{B}", 4, "Legendary Creature — Phyrexian Angel Horror",
             "Flying, vigilance, deathtouch, lifelink\nAt the beginning of your end step, proliferate.",
             "GWUB", "GWUB", "4", "4", None, "mythic", "C16", "28", 45.00, True),
            
            # Jace, the Mind Sculptor
            ("Jace, the Mind Sculptor", "{2}{U}{U}", 4, "Legendary Planeswalker — Jace",
             "+2: Look at the top card of target player's library...", "U", "U", None, None, "3",
             "mythic", "WWK", "31", 85.00, False),
            
            # Elspeth, Knight-Errant
            ("Elspeth, Knight-Errant", "{2}{W}{W}", 4, "Legendary Planeswalker — Elspeth",
             "+1: Create a 1/1 white Soldier creature token...", "W", "W", None, None, "4",
             "mythic", "ALA", "9", 12.00, False),
            
            # Doubling Season
            ("Doubling Season", "{4}{G}", 5, "Enchantment",
             "If an effect would create one or more tokens under your control, it creates twice that many of those tokens instead...",
             "G", "G", None, None, None, "rare", "RAV", "158", 55.00, False),
            
            # Command Tower
            ("Command Tower", "", 0, "Land",
             "{T}: Add one mana of any color in your commander's color identity.",
             "", "", None, None, None, "common", "C11", "259", 1.50, False),
        ]
        
        for card_data in sample_cards:
            cursor.execute("""
                INSERT INTO cards (name, mana_cost, cmc, type_line, oracle_text, colors, 
                                 color_identity, power, toughness, loyalty, rarity, set_code, 
                                 collector_number, price_usd, is_commander)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
            """, card_data)
        
        conn.commit()
        
        # Vérifier les données insérées
        cursor.execute("SELECT COUNT(*) FROM cards")
        count = cursor.fetchone()[0]
        print(f"✓ {count} cartes dans la base de données")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"✗ Erreur insertion données: {e}")
        return False

def main():
    """Fonction principale d'initialisation"""
    print("🚀 Initialisation de la base de données MTG Commander")
    print("=" * 60)
    
    # Obtenir le mot de passe
    password = get_db_password()
    
    # Tester la connexion
    if not test_connection(password):
        print("\n❌ Impossible de se connecter à PostgreSQL")
        print("Vérifiez que PostgreSQL est installé et démarré")
        return
    
    # Créer la base de données
    if not create_mtg_database(password):
        return
    
    # Installer pgvector (optionnel)
    setup_pgvector(password)
    
    # Créer les tables
    if not create_tables(password):
        return
    
    # Insérer des données de test
    if not insert_sample_data(password):
        return
    
    print("\n" + "=" * 60)
    print("✅ Base de données MTG Commander initialisée avec succès!")
    print("\n🎯 Vous pouvez maintenant utiliser:")
    print("   python main.py --colors WUBG --strategy superfriends --commander \"Atraxa, Praetors' Voice\"")
    print("   python demo.py  # Mode démo sans base de données")

if __name__ == "__main__":
    main()
