"""Extension Registry for Managing Extensions"""

import importlib
import os
from typing import Dict, Any, List, Optional, Callable
from .base import BaseExtension, AgentExtension, WorkflowExtension, DataExtension, ExportExtension


class ExtensionRegistry:
    """Registry for managing extensions"""
    
    def __init__(self, config: Dict[str, Any], logger):
        self.config = config
        self.logger = logger
        self.extensions: Dict[str, BaseExtension] = {}
        self.agent_extensions: Dict[str, AgentExtension] = {}
        self.workflow_extensions: List[WorkflowExtension] = []
        self.data_extensions: Dict[str, DataExtension] = {}
        self.export_extensions: Dict[str, ExportExtension] = {}
        self.hooks: Dict[str, List[Dict[str, Any]]] = {}
        self.extension_dir = config.get('extension_directory', 'extensions/plugins')
    
    def load_extensions(self) -> bool:
        """Load all extensions from the extension directory"""
        
        try:
            if not os.path.exists(self.extension_dir):
                self.logger.info(f"Extension directory {self.extension_dir} not found, skipping extension loading")
                return True
            
            # Load built-in extensions first
            self._load_builtin_extensions()
            
            # Load external extensions
            self._load_external_extensions()
            
            self.logger.info(f"Loaded {len(self.extensions)} extensions")
            return True
            
        except Exception as e:
            self.logger.error(f"Error loading extensions: {str(e)}")
            return False
    
    def register_extension(self, extension: BaseExtension) -> bool:
        """Register an extension"""
        
        try:
            extension_name = extension.extension_name
            
            # Check dependencies
            if not self._check_dependencies(extension):
                self.logger.error(f"Extension {extension_name} has unmet dependencies")
                return False
            
            # Initialize extension
            if not extension.initialize():
                self.logger.error(f"Failed to initialize extension {extension_name}")
                return False
            
            # Register in appropriate category
            self.extensions[extension_name] = extension
            
            if isinstance(extension, AgentExtension):
                self.agent_extensions[extension_name] = extension
            elif isinstance(extension, WorkflowExtension):
                self.workflow_extensions.append(extension)
            elif isinstance(extension, DataExtension):
                self.data_extensions[extension_name] = extension
            elif isinstance(extension, ExportExtension):
                self.export_extensions[extension_name] = extension
            
            # Register hooks
            extension.register_hooks(self)
            
            self.logger.info(f"Successfully registered extension: {extension_name}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error registering extension {extension.extension_name}: {str(e)}")
            return False
    
    def unregister_extension(self, extension_name: str) -> bool:
        """Unregister an extension"""
        
        try:
            if extension_name not in self.extensions:
                return False
            
            extension = self.extensions[extension_name]
            
            # Cleanup extension
            extension.cleanup()
            
            # Remove from registries
            del self.extensions[extension_name]
            
            if extension_name in self.agent_extensions:
                del self.agent_extensions[extension_name]
            
            self.workflow_extensions = [ext for ext in self.workflow_extensions 
                                      if ext.extension_name != extension_name]
            
            if extension_name in self.data_extensions:
                del self.data_extensions[extension_name]
            
            if extension_name in self.export_extensions:
                del self.export_extensions[extension_name]
            
            # Remove hooks
            self._remove_extension_hooks(extension_name)
            
            self.logger.info(f"Unregistered extension: {extension_name}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error unregistering extension {extension_name}: {str(e)}")
            return False
    
    def get_extension(self, extension_name: str) -> Optional[BaseExtension]:
        """Get an extension by name"""
        return self.extensions.get(extension_name)
    
    def get_agent_extensions(self) -> Dict[str, AgentExtension]:
        """Get all agent extensions"""
        return self.agent_extensions.copy()
    
    def get_workflow_extensions(self) -> List[WorkflowExtension]:
        """Get all workflow extensions"""
        return self.workflow_extensions.copy()
    
    def get_data_extensions(self) -> Dict[str, DataExtension]:
        """Get all data extensions"""
        return self.data_extensions.copy()
    
    def get_export_extensions(self) -> Dict[str, ExportExtension]:
        """Get all export extensions"""
        return self.export_extensions.copy()
    
    def register_hook(self, hook_name: str, callback: Callable, extension_name: str):
        """Register a hook"""
        
        if hook_name not in self.hooks:
            self.hooks[hook_name] = []
        
        self.hooks[hook_name].append({
            'callback': callback,
            'extension': extension_name
        })
    
    def call_hooks(self, hook_name: str, *args, **kwargs) -> List[Any]:
        """Call all hooks for a given hook name"""
        
        results = []
        
        if hook_name in self.hooks:
            for hook in self.hooks[hook_name]:
                try:
                    result = hook['callback'](*args, **kwargs)
                    results.append(result)
                except Exception as e:
                    self.logger.error(f"Error calling hook {hook_name} from {hook['extension']}: {str(e)}")
        
        return results
    
    def modify_workflow(self, workflow_steps: List[str]) -> List[str]:
        """Apply workflow modifications from all workflow extensions"""
        
        modified_steps = workflow_steps.copy()
        
        for extension in self.workflow_extensions:
            try:
                modified_steps = extension.modify_workflow(modified_steps)
            except Exception as e:
                self.logger.error(f"Error modifying workflow with {extension.extension_name}: {str(e)}")
        
        return modified_steps
    
    def get_extension_metadata(self) -> Dict[str, Dict[str, Any]]:
        """Get metadata for all extensions"""
        
        metadata = {}
        
        for name, extension in self.extensions.items():
            try:
                metadata[name] = extension.get_metadata()
            except Exception as e:
                self.logger.error(f"Error getting metadata for {name}: {str(e)}")
                metadata[name] = {'error': str(e)}
        
        return metadata
    
    def _load_builtin_extensions(self):
        """Load built-in extensions"""
        
        # Example built-in extensions that could be added
        builtin_extensions = [
            'budget_optimizer',
            'metagame_analyzer',
            'deck_tester'
        ]
        
        for ext_name in builtin_extensions:
            try:
                # Try to load from extensions/builtin/
                module_path = f"extensions.builtin.{ext_name}"
                module = importlib.import_module(module_path)
                
                # Look for Extension class
                if hasattr(module, 'Extension'):
                    extension_class = getattr(module, 'Extension')
                    extension = extension_class(self.config, self.logger)
                    self.register_extension(extension)
                
            except ImportError:
                # Extension not found, skip
                continue
            except Exception as e:
                self.logger.error(f"Error loading builtin extension {ext_name}: {str(e)}")
    
    def _load_external_extensions(self):
        """Load external extensions from the extension directory"""
        
        if not os.path.exists(self.extension_dir):
            return
        
        for item in os.listdir(self.extension_dir):
            item_path = os.path.join(self.extension_dir, item)
            
            if os.path.isdir(item_path) and not item.startswith('.'):
                try:
                    # Try to load extension module
                    module_path = f"{self.extension_dir.replace('/', '.')}.{item}"
                    module = importlib.import_module(module_path)
                    
                    # Look for Extension class
                    if hasattr(module, 'Extension'):
                        extension_class = getattr(module, 'Extension')
                        extension = extension_class(self.config, self.logger)
                        self.register_extension(extension)
                
                except Exception as e:
                    self.logger.error(f"Error loading external extension {item}: {str(e)}")
    
    def _check_dependencies(self, extension: BaseExtension) -> bool:
        """Check if extension dependencies are met"""
        
        for dependency in extension.dependencies:
            if dependency not in self.extensions:
                return False
        
        return True
    
    def _remove_extension_hooks(self, extension_name: str):
        """Remove all hooks registered by an extension"""
        
        for hook_name in list(self.hooks.keys()):
            self.hooks[hook_name] = [
                hook for hook in self.hooks[hook_name] 
                if hook['extension'] != extension_name
            ]
            
            # Remove empty hook lists
            if not self.hooks[hook_name]:
                del self.hooks[hook_name]
