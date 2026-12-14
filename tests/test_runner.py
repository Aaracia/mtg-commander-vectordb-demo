"""Test Runner for MTG Commander Deck Generator"""

import asyncio
import unittest
import sys
import os
from typing import Dict, Any, List

# Add the project root to the Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.logging import setup_logging
from config.config_manager import ConfigManager


class TestRunner:
    """Test runner for the MTG Commander Deck Generator system"""
    
    def __init__(self, config_path: str = "config/config.yaml"):
        self.config_manager = ConfigManager(config_path)
        self.config = self.config_manager.to_dict()['config']
        self.logger = setup_logging(self.config_manager.get_logging_config())
        self.test_results = {}
    
    async def run_all_tests(self) -> Dict[str, Any]:
        """Run all available tests"""
        
        self.logger.info("Starting test suite")
        
        test_suites = [
            self._test_config_loading,
            self._test_agent_initialization,
            self._test_database_connection,
            self._test_llm_connection,
            self._test_orchestrator_workflow,
            self._test_extension_system
        ]
        
        results = {}
        
        for test_suite in test_suites:
            try:
                suite_name = test_suite.__name__.replace('_test_', '')
                self.logger.info(f"Running test suite: {suite_name}")
                
                result = await test_suite()
                results[suite_name] = result
                
                if result['success']:
                    self.logger.info(f"✓ {suite_name} passed")
                else:
                    self.logger.error(f"✗ {suite_name} failed: {result.get('error', 'Unknown error')}")
                    
            except Exception as e:
                self.logger.error(f"Error running test suite {test_suite.__name__}: {str(e)}")
                results[test_suite.__name__] = {
                    'success': False,
                    'error': str(e)
                }
        
        # Generate summary
        total_tests = len(results)
        passed_tests = sum(1 for r in results.values() if r['success'])
        
        summary = {
            'total_tests': total_tests,
            'passed': passed_tests,
            'failed': total_tests - passed_tests,
            'success_rate': round((passed_tests / total_tests) * 100, 1) if total_tests > 0 else 0,
            'results': results
        }
        
        self.logger.info(f"Test suite completed: {passed_tests}/{total_tests} tests passed ({summary['success_rate']}%)")
        
        return summary
    
    async def _test_config_loading(self) -> Dict[str, Any]:
        """Test configuration loading"""
        
        try:
            # Test config loading
            config = self.config_manager.to_dict()['config']
            assert config is not None, "Config should not be None"
            assert 'database' in config, "Database config should be present"
            assert 'agents' in config, "Agents config should be present"
            
            # Test prompts loading
            prompts = self.config_manager.get_prompts_config()
            assert prompts is not None, "Prompts should not be None"
            assert 'agents' in prompts, "Agents prompts should be present"
            
            # Check that at least one agent has English prompts
            agents_prompts = prompts.get('agents', {})
            assert len(agents_prompts) > 0, "At least one agent should have prompts"
            
            # Check that commander_search has English prompts
            commander_prompts = agents_prompts.get('commander_search', {})
            assert 'en' in commander_prompts, "English prompts should be present for commander_search"
            
            return {'success': True, 'message': 'Configuration loading successful'}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    async def _test_agent_initialization(self) -> Dict[str, Any]:
        """Test agent initialization"""
        
        try:
            from agents import (
                CommanderSearchAgent, SynergySearchAgent, RulesAgent,
                LegalityAgent, StatsAgent, ManaBaseAgent, I18nAgent
            )
            
            # Mock dependencies for testing
            mock_llm_client = None
            mock_db_client = None
            mock_vector_store = None
            
            agents = [
                CommanderSearchAgent,
                SynergySearchAgent,
                RulesAgent,
                LegalityAgent,
                StatsAgent,
                ManaBaseAgent,
                I18nAgent
            ]
            
            for agent_class in agents:
                try:
                    # Test that agent class can be instantiated
                    # Agent signature: (config, db_client, llm_client, logger)
                    agent = agent_class(
                        self.config.get('agents', {}),
                        mock_db_client,
                        mock_llm_client,
                        self.logger
                    )
                    assert hasattr(agent, 'run'), f"{agent_class.__name__} should have run method"
                    assert hasattr(agent, 'agent_name'), f"{agent_class.__name__} should have agent_name"
                    
                except Exception as e:
                    return {'success': False, 'error': f"Failed to initialize {agent_class.__name__}: {str(e)}"}
            
            return {'success': True, 'message': f'Successfully initialized {len(agents)} agents'}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    async def _test_database_connection(self) -> Dict[str, Any]:
        """Test database connection (mock test)"""
        
        try:
            from db.client import DatabaseClient
            
            # This would be a real connection test in production
            # For now, just test that the class can be imported and instantiated
            db_config = self.config.get('database', {})
            
            # Mock test - in real implementation, would test actual connection
            assert 'host' in db_config, "Database host should be configured"
            assert 'database' in db_config, "Database name should be configured"
            
            return {'success': True, 'message': 'Database configuration valid (mock test)'}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    async def _test_llm_connection(self) -> Dict[str, Any]:
        """Test LLM connection (mock test)"""
        
        try:
            from utils.llm_client import OllamaClient
            
            llm_config = self.config.get('ollama', {})
            
            # Mock test - in real implementation, would test actual connection
            assert 'host' in llm_config, "Ollama host should be configured"
            assert 'port' in llm_config, "Ollama port should be configured"
            assert 'models' in llm_config, "Ollama models should be configured"
            
            return {'success': True, 'message': 'LLM configuration valid (mock test)'}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    async def _test_orchestrator_workflow(self) -> Dict[str, Any]:
        """Test orchestrator workflow"""
        
        try:
            from orchestrator import Orchestrator, WorkflowEngine
            
            # Test that orchestrator can be imported and instantiated
            orchestrator_config = self.config_manager.get_orchestrator_config()
            
            # Mock dependencies
            mock_agents = {}
            
            orchestrator = Orchestrator(
                orchestrator_config,
                mock_agents,
                self.logger
            )
            
            assert hasattr(orchestrator, 'run_workflow'), "Orchestrator should have run_workflow method"
            assert hasattr(orchestrator, 'run_single_agent'), "Orchestrator should have run_single_agent method"
            
            return {'success': True, 'message': 'Orchestrator workflow structure valid'}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    async def _test_extension_system(self) -> Dict[str, Any]:
        """Test extension system"""
        
        try:
            from extensions import ExtensionRegistry, BaseExtension
            
            # Test extension registry
            extension_config = self.config.get('extensions', {})
            registry = ExtensionRegistry(extension_config, self.logger)
            
            assert hasattr(registry, 'load_extensions'), "Registry should have load_extensions method"
            assert hasattr(registry, 'register_extension'), "Registry should have register_extension method"
            
            # Test that built-in extensions can be imported
            try:
                from extensions.builtin.budget_optimizer import Extension as BudgetExtension
                extension = BudgetExtension(self.config, self.logger)
                assert hasattr(extension, 'initialize'), "Extension should have initialize method"
                assert hasattr(extension, 'get_metadata'), "Extension should have get_metadata method"
            except ImportError:
                # Extension not found, which is okay for testing
                pass
            
            return {'success': True, 'message': 'Extension system structure valid'}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def run_unit_tests(self) -> Dict[str, Any]:
        """Run unit tests using unittest framework"""
        
        # Discover and run unit tests
        loader = unittest.TestLoader()
        start_dir = 'tests'
        suite = loader.discover(start_dir, pattern='test_*.py')
        
        # Run tests
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        
        return {
            'tests_run': result.testsRun,
            'failures': len(result.failures),
            'errors': len(result.errors),
            'success': result.wasSuccessful()
        }


async def main():
    """Main test runner entry point"""
    
    runner = TestRunner()
    results = await runner.run_all_tests()
    
    print("\n" + "="*50)
    print("TEST SUMMARY")
    print("="*50)
    print(f"Total Tests: {results['total_tests']}")
    print(f"Passed: {results['passed']}")
    print(f"Failed: {results['failed']}")
    print(f"Success Rate: {results['success_rate']}%")
    
    if results['failed'] > 0:
        print("\nFailed Tests:")
        for test_name, result in results['results'].items():
            if not result['success']:
                print(f"  - {test_name}: {result.get('error', 'Unknown error')}")
    
    return results['success_rate'] == 100.0


if __name__ == "__main__":
    success = asyncio.run(main())
    exit(0 if success else 1)
