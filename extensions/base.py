"""Base Extension Class for MTG Commander Deck Generator Extensions"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from utils.types import Agent, Message, Result, State


class BaseExtension(ABC):
    """Base class for all extensions"""
    
    def __init__(self, config: Dict[str, Any], logger):
        self.config = config
        self.logger = logger
        self.extension_name = self.__class__.__name__
        self.version = "1.0.0"
        self.dependencies = []
        self.hooks = []
    
    @abstractmethod
    def initialize(self) -> bool:
        """Initialize the extension. Return True if successful."""
        pass
    
    @abstractmethod
    def get_metadata(self) -> Dict[str, Any]:
        """Return extension metadata"""
        pass
    
    def cleanup(self):
        """Cleanup resources when extension is unloaded"""
        pass
    
    def register_hooks(self, hook_registry):
        """Register extension hooks with the system"""
        for hook in self.hooks:
            hook_registry.register(hook['name'], hook['callback'], self.extension_name)


class AgentExtension(BaseExtension):
    """Base class for agent extensions"""
    
    @abstractmethod
    def create_agent(self, config: Dict[str, Any], llm_client, db_client, 
                    vector_store, logger) -> Agent:
        """Create and return the agent instance"""
        pass
    
    @abstractmethod
    def get_agent_config_schema(self) -> Dict[str, Any]:
        """Return the configuration schema for this agent"""
        pass


class WorkflowExtension(BaseExtension):
    """Base class for workflow extensions"""
    
    @abstractmethod
    def modify_workflow(self, workflow_steps: List[str]) -> List[str]:
        """Modify the workflow steps and return the new sequence"""
        pass
    
    @abstractmethod
    def get_workflow_dependencies(self) -> Dict[str, List[str]]:
        """Return workflow dependencies for this extension"""
        pass


class DataExtension(BaseExtension):
    """Base class for data source extensions"""
    
    @abstractmethod
    async def fetch_data(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Fetch data from the external source"""
        pass
    
    @abstractmethod
    def get_data_schema(self) -> Dict[str, Any]:
        """Return the data schema provided by this extension"""
        pass


class ExportExtension(BaseExtension):
    """Base class for export format extensions"""
    
    @abstractmethod
    def export_deck(self, deck_data: Dict[str, Any], format_options: Dict[str, Any]) -> str:
        """Export deck in the custom format"""
        pass
    
    @abstractmethod
    def get_export_format_name(self) -> str:
        """Return the name of the export format"""
        pass
    
    @abstractmethod
    def get_export_options_schema(self) -> Dict[str, Any]:
        """Return the schema for export options"""
        pass
