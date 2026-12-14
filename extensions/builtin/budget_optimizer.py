"""Budget Optimizer Extension - Example extension for budget-aware deck optimization"""

from typing import Dict, Any, List, Optional
from extensions.base import AgentExtension
from utils.types import Agent, Message, Result, State
from utils.llm_client import OllamaClient


class BudgetOptimizerAgent(Agent):
    """Agent for optimizing deck within budget constraints"""
    
    def __init__(self, config: Dict[str, Any], llm_client: OllamaClient, 
                 db_client, vector_store, logger):
        super().__init__(config, llm_client, db_client, vector_store, logger)
        self.agent_name = "budget_optimizer"
        self.default_budget = config.get('default_budget', 100)
        self.budget_tiers = config.get('budget_tiers', {
            'budget': 50,
            'mid': 150,
            'high': 500,
            'no_limit': 9999
        })
    
    async def run(self, input_msg: Message, context: State) -> Result:
        """Optimize deck for budget constraints"""
        
        try:
            self.logger.info(f"Starting {self.agent_name} agent")
            
            deck_data = input_msg.content.get('deck_data', {})
            target_budget = input_msg.content.get('budget', self.default_budget)
            
            # Analyze current deck cost
            current_cost = await self._calculate_deck_cost(deck_data)
            
            # Generate budget alternatives if over budget
            alternatives = []
            if current_cost > target_budget:
                alternatives = await self._generate_budget_alternatives(
                    deck_data, target_budget
                )
            
            # Generate upgrade paths for higher budgets
            upgrade_paths = await self._generate_upgrade_paths(deck_data, target_budget)
            
            result = Result(
                agent_name=self.agent_name,
                success=True,
                data={
                    'current_cost': current_cost,
                    'target_budget': target_budget,
                    'within_budget': current_cost <= target_budget,
                    'budget_alternatives': alternatives,
                    'upgrade_paths': upgrade_paths,
                    'budget_analysis': await self._analyze_budget_distribution(deck_data)
                },
                metadata={
                    'cost_difference': current_cost - target_budget,
                    'alternatives_count': len(alternatives),
                    'upgrade_paths_count': len(upgrade_paths)
                }
            )
            
            self.logger.info(f"{self.agent_name} agent completed successfully")
            return result
            
        except Exception as e:
            self.logger.error(f"Error in {self.agent_name} agent: {str(e)}")
            return Result(
                agent_name=self.agent_name,
                success=False,
                error=str(e),
                data={}
            )
    
    async def _calculate_deck_cost(self, deck_data: Dict[str, Any]) -> float:
        """Calculate total deck cost"""
        
        total_cost = 0.0
        
        # Add commander cost
        commander = deck_data.get('commander', {})
        if commander:
            total_cost += commander.get('price_usd', 0.0)
        
        # Add mainboard cost
        for card in deck_data.get('mainboard', []):
            total_cost += card.get('price_usd', 0.0)
        
        return round(total_cost, 2)
    
    async def _generate_budget_alternatives(self, deck_data: Dict[str, Any], 
                                          target_budget: float) -> List[Dict[str, Any]]:
        """Generate budget-friendly alternatives for expensive cards"""
        
        alternatives = []
        
        # Find expensive cards that need alternatives
        expensive_cards = []
        
        for card in deck_data.get('mainboard', []):
            price = card.get('price_usd', 0.0)
            if price > target_budget * 0.1:  # Cards over 10% of budget
                expensive_cards.append(card)
        
        # Generate alternatives for each expensive card
        for card in expensive_cards:
            card_alternatives = await self._find_budget_alternatives(card, target_budget)
            if card_alternatives:
                alternatives.append({
                    'original_card': card,
                    'alternatives': card_alternatives
                })
        
        return alternatives
    
    async def _find_budget_alternatives(self, card: Dict[str, Any], 
                                      budget: float) -> List[Dict[str, Any]]:
        """Find budget alternatives for a specific card"""
        
        # This would query the database for similar cards with lower prices
        # For now, return a placeholder
        
        card_type = card.get('type_line', '')
        max_price = min(budget * 0.05, float(card.get('price_usd', 0)) * 0.5)
        
        # Simulate database query for alternatives
        alternatives = [
            {
                'name': f"Budget Alternative to {card.get('name', 'Unknown')}",
                'price_usd': max_price,
                'similarity_score': 0.8,
                'reason': 'Similar effect at lower cost'
            }
        ]
        
        return alternatives
    
    async def _generate_upgrade_paths(self, deck_data: Dict[str, Any], 
                                    current_budget: float) -> List[Dict[str, Any]]:
        """Generate upgrade paths for higher budget tiers"""
        
        upgrade_paths = []
        
        for tier_name, tier_budget in self.budget_tiers.items():
            if tier_budget > current_budget:
                upgrades = await self._find_upgrades_for_budget(deck_data, tier_budget)
                if upgrades:
                    upgrade_paths.append({
                        'tier': tier_name,
                        'budget': tier_budget,
                        'upgrades': upgrades
                    })
        
        return upgrade_paths
    
    async def _find_upgrades_for_budget(self, deck_data: Dict[str, Any], 
                                      budget: float) -> List[Dict[str, Any]]:
        """Find upgrade suggestions for a specific budget"""
        
        # This would analyze the deck and suggest premium alternatives
        # For now, return placeholder upgrades
        
        upgrades = [
            {
                'category': 'Mana Base',
                'suggestions': [
                    'Upgrade to fetch lands',
                    'Add shock lands',
                    'Include premium dual lands'
                ],
                'estimated_cost': budget * 0.3
            },
            {
                'category': 'Key Pieces',
                'suggestions': [
                    'Upgrade to premium versions',
                    'Add powerful synergy pieces'
                ],
                'estimated_cost': budget * 0.4
            }
        ]
        
        return upgrades
    
    async def _analyze_budget_distribution(self, deck_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze how budget is distributed across card categories"""
        
        categories = {
            'commander': 0.0,
            'lands': 0.0,
            'creatures': 0.0,
            'spells': 0.0,
            'artifacts': 0.0,
            'other': 0.0
        }
        
        # Commander cost
        commander = deck_data.get('commander', {})
        if commander:
            categories['commander'] = commander.get('price_usd', 0.0)
        
        # Categorize mainboard cards
        for card in deck_data.get('mainboard', []):
            price = card.get('price_usd', 0.0)
            type_line = card.get('type_line', '').lower()
            
            if 'land' in type_line:
                categories['lands'] += price
            elif 'creature' in type_line:
                categories['creatures'] += price
            elif any(t in type_line for t in ['instant', 'sorcery', 'enchantment']):
                categories['spells'] += price
            elif 'artifact' in type_line:
                categories['artifacts'] += price
            else:
                categories['other'] += price
        
        total_cost = sum(categories.values())
        
        # Calculate percentages
        percentages = {}
        for category, cost in categories.items():
            percentages[category] = round((cost / total_cost * 100) if total_cost > 0 else 0, 1)
        
        return {
            'costs': categories,
            'percentages': percentages,
            'total_cost': round(total_cost, 2)
        }


class Extension(AgentExtension):
    """Budget Optimizer Extension"""
    
    def __init__(self, config: Dict[str, Any], logger):
        super().__init__(config, logger)
        self.extension_name = "BudgetOptimizer"
        self.version = "1.0.0"
        self.dependencies = []
        self.hooks = [
            {
                'name': 'post_deck_generation',
                'callback': self._optimize_deck_budget
            }
        ]
    
    def initialize(self) -> bool:
        """Initialize the budget optimizer extension"""
        
        try:
            self.logger.info("Initializing Budget Optimizer extension")
            return True
        except Exception as e:
            self.logger.error(f"Failed to initialize Budget Optimizer: {str(e)}")
            return False
    
    def get_metadata(self) -> Dict[str, Any]:
        """Return extension metadata"""
        
        return {
            'name': self.extension_name,
            'version': self.version,
            'description': 'Optimizes MTG Commander decks for budget constraints',
            'author': 'MTG Deck Generator Team',
            'dependencies': self.dependencies,
            'hooks': [hook['name'] for hook in self.hooks],
            'agent_type': 'budget_optimizer'
        }
    
    def create_agent(self, config: Dict[str, Any], llm_client, db_client, 
                    vector_store, logger) -> Agent:
        """Create and return the budget optimizer agent"""
        
        return BudgetOptimizerAgent(config, llm_client, db_client, vector_store, logger)
    
    def get_agent_config_schema(self) -> Dict[str, Any]:
        """Return the configuration schema for the budget optimizer agent"""
        
        return {
            'type': 'object',
            'properties': {
                'default_budget': {
                    'type': 'number',
                    'default': 100,
                    'description': 'Default budget limit in USD'
                },
                'budget_tiers': {
                    'type': 'object',
                    'properties': {
                        'budget': {'type': 'number', 'default': 50},
                        'mid': {'type': 'number', 'default': 150},
                        'high': {'type': 'number', 'default': 500},
                        'no_limit': {'type': 'number', 'default': 9999}
                    }
                }
            }
        }
    
    def _optimize_deck_budget(self, deck_data: Dict[str, Any], context: Dict[str, Any]):
        """Hook callback to optimize deck budget after generation"""
        
        budget = context.get('budget')
        if budget:
            self.logger.info(f"Applying budget optimization for ${budget}")
            # This would trigger budget optimization logic
            return {'budget_optimized': True, 'target_budget': budget}
        
        return {'budget_optimized': False}
