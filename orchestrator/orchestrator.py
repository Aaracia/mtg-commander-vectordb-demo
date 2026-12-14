"""Main Orchestrator - Coordinates all agents in the workflow"""

import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime
import time

from utils.types import Message, State, Result
from utils.validation import DeckRequest
from agents.commander_search.agent import CommanderSearchAgent
from agents.synergy_search.agent import SynergySearchAgent
from agents.rules.agent import RulesAgent
from agents.legality.agent import LegalityAgent
from agents.stats.agent import StatsAgent
from agents.mana_base.agent import ManaBaseAgent
from agents.i18n.agent import I18nAgent
from .workflow import WorkflowEngine


class Orchestrator:
    """Main orchestrator that manages the multi-agent workflow"""
    
    def __init__(self, config, db_client, logger):
        self.config = config
        self.db_client = db_client
        self.logger = logger
        
        # Workflow configuration
        self.workflow_config = config.get_orchestrator_config()
        self.agent_timeout = self.workflow_config.get('agent_timeout', 60)
        self.workflow_timeout = self.workflow_config.get('workflow_timeout', 300)
        self.retry_config = self.workflow_config.get('retry_strategy', {})
        
        # Agent instances
        self.agents: Dict[str, Any] = {}
        
        # Workflow engine
        self.workflow_engine = WorkflowEngine(
            agent_order=self.workflow_config.get('agent_order', []),
            parallel_agents=self.workflow_config.get('parallel_agents', []),
            logger=logger
        )
        
        # State management
        self.current_state = State()
        
    async def initialize(self):
        """Initialize all agents"""
        try:
            self.logger.info("Initializing orchestrator and agents")
            
            # Get LLM client
            llm_client = self._create_llm_client()
            
            # Initialize agents
            agent_configs = self.config.get_agent_configs()
            
            self.agents['commander_search'] = CommanderSearchAgent(
                config=agent_configs.get('commander_search', {}),
                db_client=self.db_client,
                llm_client=llm_client,
                logger=self.logger.getChild('commander_search')
            )
            
            self.agents['synergy_search'] = SynergySearchAgent(
                config=agent_configs.get('synergy_search', {}),
                db_client=self.db_client,
                llm_client=llm_client,
                logger=self.logger.getChild('synergy_search')
            )
            
            self.agents['rules'] = RulesAgent(
                config=agent_configs.get('rules', {}),
                db_client=self.db_client,
                llm_client=llm_client,
                logger=self.logger.getChild('rules')
            )
            
            self.agents['legality'] = LegalityAgent(
                config=agent_configs.get('legality', {}),
                db_client=self.db_client,
                llm_client=llm_client,
                logger=self.logger.getChild('legality')
            )
            
            self.agents['stats'] = StatsAgent(
                config=agent_configs.get('stats', {}),
                db_client=self.db_client,
                llm_client=llm_client,
                logger=self.logger.getChild('stats')
            )
            
            self.agents['mana_base'] = ManaBaseAgent(
                config=agent_configs.get('mana_base', {}),
                db_client=self.db_client,
                llm_client=llm_client,
                logger=self.logger.getChild('mana_base')
            )
            
            self.agents['i18n'] = I18nAgent(
                config=agent_configs.get('i18n', {}),
                db_client=self.db_client,
                llm_client=llm_client,
                logger=self.logger.getChild('i18n')
            )
            
            self.logger.info(f"Initialized {len(self.agents)} agents successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to initialize orchestrator: {e}")
            raise
    
    async def run_workflow(self, request: DeckRequest) -> Dict[str, Any]:
        """Run the complete workflow for deck generation"""
        start_time = time.time()
        
        try:
            self.logger.info(f"Starting workflow for {request.colors} {request.strategy} deck")
            
            # Initialize state with request
            self.current_state = State({
                'request': request.to_dict(),
                'colors': request.colors,
                'strategy': request.strategy,
                'budget': request.budget,
                'language': request.language,
                'commander': request.commander,
                'power_level': request.power_level,
                'start_time': start_time,
                'workflow_id': f"deck_{int(start_time)}"
            })
            
            # Execute workflow
            result = await self.workflow_engine.execute(
                agents=self.agents,
                initial_state=self.current_state,
                timeout=self.workflow_timeout
            )
            
            # Calculate execution time
            execution_time = time.time() - start_time
            result['execution_time'] = execution_time
            
            self.logger.info(f"Workflow completed in {execution_time:.2f} seconds")
            return result
            
        except asyncio.TimeoutError:
            self.logger.error(f"Workflow timed out after {self.workflow_timeout} seconds")
            raise
        except Exception as e:
            self.logger.error(f"Workflow failed: {e}")
            raise
    
    async def run_single_agent(self, agent_name: str, input_msg: Message, 
                             context: Optional[State] = None) -> Result:
        """Run a single agent for testing or debugging"""
        
        if agent_name not in self.agents:
            raise ValueError(f"Unknown agent: {agent_name}")
        
        agent = self.agents[agent_name]
        state = context or self.current_state
        
        try:
            self.logger.info(f"Running single agent: {agent_name}")
            
            # Run agent with timeout
            result = await asyncio.wait_for(
                agent.run(input_msg, state),
                timeout=self.agent_timeout
            )
            
            return result
            
        except asyncio.TimeoutError:
            self.logger.error(f"Agent {agent_name} timed out")
            return Result.error(f"Agent {agent_name} timed out after {self.agent_timeout} seconds")
        except Exception as e:
            self.logger.error(f"Agent {agent_name} failed: {e}")
            return Result.error(str(e))
    
    async def validate_workflow_state(self) -> bool:
        """Validate the current workflow state"""
        
        required_fields = ['colors', 'strategy', 'request']
        
        for field in required_fields:
            if field not in self.current_state.data:
                self.logger.error(f"Missing required field in state: {field}")
                return False
        
        return True
    
    def get_workflow_status(self) -> Dict[str, Any]:
        """Get current workflow status"""
        
        return {
            'state': self.current_state.to_dict(),
            'agents_initialized': len(self.agents),
            'workflow_engine_status': self.workflow_engine.get_status(),
            'current_time': datetime.now().isoformat()
        }
    
    async def cleanup(self):
        """Cleanup resources"""
        
        self.logger.info("Cleaning up orchestrator")
        
        # Cleanup agents if they have cleanup methods
        for agent_name, agent in self.agents.items():
            if hasattr(agent, 'cleanup'):
                try:
                    await agent.cleanup()
                except Exception as e:
                    self.logger.warning(f"Failed to cleanup agent {agent_name}: {e}")
        
        # Cleanup LLM client if it has a close method
        if hasattr(self, 'llm_client') and hasattr(self.llm_client, 'close'):
            try:
                await self.llm_client.close()
            except Exception as e:
                self.logger.warning(f"Failed to cleanup LLM client: {e}")
        
        # Also cleanup agents' LLM clients
        for agent_name, agent in self.agents.items():
            if hasattr(agent, 'llm_client') and hasattr(agent.llm_client, 'close'):
                try:
                    await agent.llm_client.close()
                except Exception as e:
                    self.logger.warning(f"Failed to cleanup LLM client for agent {agent_name}: {e}")
        
        # Clear state
        self.current_state = State()
        
        self.logger.info("Orchestrator cleanup completed")
    
    def _create_llm_client(self):
        """Create LLM client based on configuration"""
        from utils.llm_client import OllamaClient
        
        ollama_config = self.config.get_ollama_config()
        return OllamaClient(
            host=ollama_config.get('host', 'localhost'),
            port=ollama_config.get('port', 11434),
            model=ollama_config.get('models', {}).get('llm', 'llama3.2:latest'),
            **ollama_config.get('chat_params', {})
        )
    
    async def handle_agent_failure(self, agent_name: str, error: Exception, 
                                 retry_count: int = 0) -> Optional[Result]:
        """Handle agent failure with retry logic"""
        
        max_retries = self.retry_config.get('max_retries', 3)
        backoff_factor = self.retry_config.get('backoff_factor', 2)
        retry_delay = self.retry_config.get('retry_delay', 1)
        
        if retry_count >= max_retries:
            self.logger.error(f"Agent {agent_name} failed after {max_retries} retries: {error}")
            return None
        
        # Calculate delay with exponential backoff
        delay = retry_delay * (backoff_factor ** retry_count)
        
        self.logger.warning(f"Agent {agent_name} failed (attempt {retry_count + 1}), retrying in {delay}s: {error}")
        
        await asyncio.sleep(delay)
        return await self.run_single_agent(agent_name, Message({}), self.current_state)
