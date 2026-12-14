"""Configuration Manager - Centralized configuration loading and management"""

import yaml
import os
from typing import Dict, Any, Optional
from pathlib import Path


class ConfigManager:
    """Manages configuration loading and access for the multi-agent system"""
    
    def __init__(self, config_path: str = "config/config.yaml"):
        self.config_path = Path(config_path)
        self.config: Dict[str, Any] = {}
        self.prompts_config: Dict[str, Any] = {}
        
        # Load configurations
        self._load_config()
        self._load_prompts()
    
    def _load_config(self):
        """Load main configuration file"""
        try:
            if not self.config_path.exists():
                raise FileNotFoundError(f"Configuration file not found: {self.config_path}")
            
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self.config = yaml.safe_load(f) or {}
            
        except Exception as e:
            raise RuntimeError(f"Failed to load configuration: {e}")
    
    def _load_prompts(self):
        """Load prompts configuration"""
        try:
            prompts_path = Path("prompts/agent_prompts.yaml")
            
            if prompts_path.exists():
                with open(prompts_path, 'r', encoding='utf-8') as f:
                    self.prompts_config = yaml.safe_load(f) or {}
            else:
                print(f"Warning: Prompts file not found: {prompts_path}")
                self.prompts_config = {}
        
        except Exception as e:
            print(f"Warning: Failed to load prompts configuration: {e}")
            self.prompts_config = {}
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value using dot notation"""
        keys = key.split('.')
        value = self.config
        
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        
        return value
    
    def get_database_config(self) -> Dict[str, Any]:
        """Get database configuration with resolved credentials"""
        try:
            # Import here to avoid circular imports
            from .credentials import load_credentials
            creds_manager = load_credentials()
            return creds_manager.get_database_config()
        except Exception:
            # Fallback to raw config if credentials system fails
            return self.config.get('database', {})
    
    def get_vector_store_config(self) -> Dict[str, Any]:
        """Get vector store configuration"""
        return self.config.get('vector_store', {})
    
    def get_ollama_config(self) -> Dict[str, Any]:
        """Get Ollama configuration with resolved credentials"""
        try:
            # Import here to avoid circular imports
            from .credentials import load_credentials
            creds_manager = load_credentials()
            return creds_manager.get_ollama_config()
        except Exception:
            # Fallback to raw config if credentials system fails
            return self.config.get('ollama', {})
    
    def get_edhrec_config(self) -> Dict[str, Any]:
        """Get EDHREC configuration"""
        return self.config.get('edhrec', {})
    
    def get_orchestrator_config(self) -> Dict[str, Any]:
        """Get orchestrator configuration"""
        return self.config.get('orchestrator', {})
    
    def get_agent_configs(self) -> Dict[str, Any]:
        """Get all agent configurations"""
        return self.config.get('agents', {})
    
    def get_agent_config(self, agent_name: str) -> Dict[str, Any]:
        """Get configuration for a specific agent"""
        return self.config.get('agents', {}).get(agent_name, {})
    
    def get_logging_config(self) -> Dict[str, Any]:
        """Get logging configuration"""
        return self.config.get('logging', {})
    
    def get_export_config(self) -> Dict[str, Any]:
        """Get export configuration"""
        return self.config.get('export', {})
    
    def get_data_config(self) -> Dict[str, Any]:
        """Get data paths configuration"""
        return self.config.get('data', {})
    
    def get_language(self) -> str:
        """Get global language setting"""
        return self.config.get('language', 'en')
    
    def get_agent_language(self, agent_name: str) -> str:
        """Get language setting for specific agent (with fallback to global)"""
        agent_config = self.get_agent_config(agent_name)
        return agent_config.get('language', self.get_language())
    
    def get_prompts_config(self) -> Dict[str, Any]:
        """Get prompts configuration"""
        return self.prompts_config
    
    def get_agent_prompt(self, agent_name: str, language: Optional[str] = None) -> str:
        """Get prompt for specific agent in specified language"""
        language = language or self.get_language()
        
        agents = self.prompts_config.get('agents', {})
        agent_prompts = agents.get(agent_name, {})
        
        if language in agent_prompts:
            return agent_prompts[language]
        elif 'en' in agent_prompts:
            return agent_prompts['en']  # Fallback to English
        else:
            return f"No prompt configured for agent: {agent_name}"
    
    def get_extensions_config(self) -> Dict[str, Any]:
        """Get extensions configuration"""
        return self.config.get('extensions', {})
    
    def is_extension_enabled(self, extension_name: str) -> bool:
        """Check if an extension is enabled"""
        extensions = self.get_extensions_config()
        return extensions.get('enabled', False) and extension_name in extensions.get('future_agents', [])
    
    def validate_config(self) -> Dict[str, Any]:
        """Validate configuration completeness"""
        issues = []
        warnings = []
        
        # Required sections
        required_sections = ['database', 'ollama', 'orchestrator', 'agents']
        for section in required_sections:
            if section not in self.config:
                issues.append(f"Missing required section: {section}")
        
        # Database validation
        db_config = self.get_database_config()
        required_db_fields = ['host', 'port', 'dbname', 'user']
        for field in required_db_fields:
            if field not in db_config:
                issues.append(f"Missing database field: {field}")
        
        # Ollama validation
        ollama_config = self.get_ollama_config()
        if 'models' not in ollama_config:
            issues.append("Missing Ollama models configuration")
        else:
            models = ollama_config['models']
            if 'llm' not in models:
                issues.append("Missing LLM model configuration")
            if 'embedding' not in models:
                issues.append("Missing embedding model configuration")
        
        # Agent validation
        agents_config = self.get_agent_configs()
        expected_agents = [
            'commander_search', 'synergy_search', 'rules', 
            'legality', 'stats', 'mana_base', 'i18n'
        ]
        for agent in expected_agents:
            if agent not in agents_config:
                warnings.append(f"Missing agent configuration: {agent}")
        
        # Prompts validation
        if not self.prompts_config:
            warnings.append("No prompts configuration loaded")
        else:
            prompts_agents = self.prompts_config.get('agents', {})
            for agent in expected_agents:
                if agent not in prompts_agents:
                    warnings.append(f"Missing prompts for agent: {agent}")
        
        # Language validation
        language = self.get_language()
        if language not in ['en', 'fr']:
            warnings.append(f"Unsupported language: {language}")
        
        return {
            'valid': len(issues) == 0,
            'issues': issues,
            'warnings': warnings
        }
    
    def reload_config(self):
        """Reload configuration from files"""
        self._load_config()
        self._load_prompts()
    
    def update_config(self, updates: Dict[str, Any]):
        """Update configuration in memory (not persisted)"""
        self._deep_update(self.config, updates)
    
    def _deep_update(self, base_dict: Dict[str, Any], update_dict: Dict[str, Any]):
        """Deep update dictionary"""
        for key, value in update_dict.items():
            if key in base_dict and isinstance(base_dict[key], dict) and isinstance(value, dict):
                self._deep_update(base_dict[key], value)
            else:
                base_dict[key] = value
    
    def get_environment_overrides(self) -> Dict[str, Any]:
        """Get configuration overrides from environment variables"""
        overrides = {}
        
        # Database overrides
        if os.getenv('DB_HOST'):
            overrides['database.host'] = os.getenv('DB_HOST')
        if os.getenv('DB_PORT'):
            overrides['database.port'] = int(os.getenv('DB_PORT'))
        if os.getenv('DB_NAME'):
            overrides['database.dbname'] = os.getenv('DB_NAME')
        if os.getenv('DB_USER'):
            overrides['database.user'] = os.getenv('DB_USER')
        if os.getenv('DB_PASSWORD'):
            overrides['database.password'] = os.getenv('DB_PASSWORD')
        
        # Ollama overrides
        if os.getenv('OLLAMA_HOST'):
            overrides['ollama.host'] = os.getenv('OLLAMA_HOST')
        if os.getenv('OLLAMA_PORT'):
            overrides['ollama.port'] = int(os.getenv('OLLAMA_PORT'))
        
        # Language override
        if os.getenv('LANGUAGE'):
            overrides['language'] = os.getenv('LANGUAGE')
        
        return overrides
    
    def apply_environment_overrides(self):
        """Apply environment variable overrides"""
        overrides = self.get_environment_overrides()
        
        for key, value in overrides.items():
            keys = key.split('.')
            target = self.config
            
            for k in keys[:-1]:
                if k not in target:
                    target[k] = {}
                target = target[k]
            
            target[keys[-1]] = value
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary"""
        return {
            'config': self.config,
            'prompts': self.prompts_config,
            'config_path': str(self.config_path)
        }
