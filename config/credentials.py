#!/usr/bin/env python3
"""
Gestionnaire centralisé des credentials et configurations sensibles
Gère les variables d'environnement et la sécurité des logins
"""

import os
import yaml
import re
from typing import Dict, Any, Optional
from pathlib import Path


class CredentialsManager:
    """Gestionnaire centralisé des credentials"""
    
    def __init__(self, config_path: str = "config/config.yaml"):
        self.config_path = Path(config_path)
        self.config_data: Dict[str, Any] = {}
        self.env_cache: Dict[str, str] = {}
        self.load_config()
    
    def load_config(self) -> None:
        """Charger la configuration avec substitution des variables d'environnement"""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                config_content = f.read()
            
            # Substituer les variables d'environnement
            config_content = self._substitute_env_vars(config_content)
            
            # Parser le YAML
            self.config_data = yaml.safe_load(config_content)
            
        except Exception as e:
            raise Exception(f"Erreur chargement configuration: {e}")
    
    def _substitute_env_vars(self, content: str) -> str:
        """Substituer les variables d'environnement dans le contenu YAML"""
        # Pattern: ${VAR_NAME:default_value}
        pattern = r'\$\{([^:}]+):([^}]*)\}'
        
        def replace_var(match):
            var_name = match.group(1)
            default_value = match.group(2)
            
            # Chercher dans le cache d'abord
            if var_name in self.env_cache:
                return self.env_cache[var_name]
            
            # Chercher dans les variables d'environnement
            env_value = os.getenv(var_name)
            if env_value is not None:
                self.env_cache[var_name] = env_value
                return env_value
            
            # Utiliser la valeur par défaut
            self.env_cache[var_name] = default_value
            return default_value
        
        return re.sub(pattern, replace_var, content)
    
    def get_database_config(self) -> Dict[str, Any]:
        """Obtenir la configuration de base de données avec credentials"""
        db_config = self.config_data.get('database', {}).copy()
        
        # Si le mot de passe n'est pas défini, laisser vide
        # L'utilisateur peut le définir via variable d'environnement
        if not db_config.get('password'):
            print("Note: DB_PASSWORD non defini. Definissez la variable d'environnement.")
        
        return db_config
    
    def get_ollama_config(self) -> Dict[str, Any]:
        """Obtenir la configuration Ollama avec credentials"""
        ollama_config = self.config_data.get('ollama', {}).copy()
        
        # API key optionnelle pour Ollama
        if not ollama_config.get('api_key'):
            ollama_config['api_key'] = None
        
        return ollama_config
    
    def get_edhrec_config(self) -> Dict[str, Any]:
        """Obtenir la configuration EDHREC"""
        return self.config_data.get('edhrec', {})
    
    def get_all_credentials(self) -> Dict[str, Dict[str, Any]]:
        """Obtenir tous les credentials organisés par service"""
        return {
            'database': self.get_database_config(),
            'ollama': self.get_ollama_config(),
            'edhrec': self.get_edhrec_config()
        }
    
    def _prompt_for_password(self, service: str) -> str:
        """Demander un mot de passe de manière sécurisée"""
        print(f"Mot de passe {service} requis. Definissez la variable d'environnement.")
        return ""
    
    def set_env_var(self, var_name: str, value: str) -> None:
        """Définir une variable d'environnement pour cette session"""
        os.environ[var_name] = value
        self.env_cache[var_name] = value
    
    def validate_credentials(self) -> Dict[str, bool]:
        """Valider tous les credentials"""
        results = {}
        
        # Valider PostgreSQL
        try:
            db_config = self.get_database_config()
            required_fields = ['host', 'port', 'database', 'user', 'password']
            results['database'] = all(db_config.get(field) for field in required_fields)
        except Exception:
            results['database'] = False
        
        # Valider Ollama
        try:
            ollama_config = self.get_ollama_config()
            required_fields = ['host', 'port']
            results['ollama'] = all(ollama_config.get(field) for field in required_fields)
        except Exception:
            results['ollama'] = False
        
        # EDHREC ne nécessite pas de credentials
        results['edhrec'] = True
        
        return results
    
    def create_env_template(self) -> str:
        """Créer un template de fichier .env"""
        template = """# Configuration MTG Commander Deck Generator
# Copiez ce fichier vers .env et remplissez vos credentials

# PostgreSQL Database
DB_HOST=localhost
DB_PORT=5432
DB_NAME=mtg_commander
DB_USER=postgres
DB_PASSWORD=your_postgres_password

# Ollama LLM Service
OLLAMA_HOST=localhost
OLLAMA_PORT=11434
OLLAMA_API_KEY=
OLLAMA_LLM_MODEL=llama3.2:latest
OLLAMA_EMBEDDING_MODEL=nomic-embed-text:latest

# Application Settings
LANGUAGE=en
LOG_LEVEL=INFO
"""
        return template
    
    def save_env_template(self, path: str = ".env.template") -> None:
        """Sauvegarder le template .env"""
        template = self.create_env_template()
        with open(path, 'w', encoding='utf-8') as f:
            f.write(template)
        print(f"Template .env sauvegardé: {path}")


def load_credentials() -> CredentialsManager:
    """Fonction utilitaire pour charger les credentials"""
    return CredentialsManager()


def test_credentials() -> None:
    """Tester la configuration des credentials"""
    print("Test des credentials centralises")
    print("=" * 50)
    
    try:
        creds = load_credentials()
        
        # Valider tous les credentials
        validation = creds.validate_credentials()
        
        for service, is_valid in validation.items():
            status = "OK" if is_valid else "KO"
            print(f"{status} {service.capitalize()}: {'Valide' if is_valid else 'Invalide'}")
        
        # Afficher la configuration (sans mots de passe)
        print("\nConfiguration chargee:")
        all_creds = creds.get_all_credentials()
        
        for service, config in all_creds.items():
            print(f"\n{service.upper()}:")
            for key, value in config.items():
                if 'password' in key.lower() or 'key' in key.lower():
                    display_value = "*" * len(str(value)) if value else "(vide)"
                else:
                    display_value = value
                print(f"  {key}: {display_value}")
        
        print(f"\nVariables d'environnement utilisees: {len(creds.env_cache)}")
        for var_name in creds.env_cache.keys():
            print(f"  - {var_name}")
        
    except Exception as e:
        print(f"Erreur: {e}")


if __name__ == "__main__":
    test_credentials()
