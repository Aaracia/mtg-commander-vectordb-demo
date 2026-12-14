"""Rules Agent - Provides rules clarifications and interaction explanations"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass
import asyncio

from utils.types import Agent, Message, State, Result
from db.vector_store import VectorStore
from db.queries import RulesQueries
from .interpreter import RulesInterpreter


class RulesAgent(Agent):
    """Agent responsible for rules clarifications and interactions"""
    
    def __init__(self, config: Dict[str, Any], db_client, llm_client, logger):
        super().__init__(config, db_client, llm_client, logger)
        self.vector_store = VectorStore(db_client, config.get('vector_search', {}))
        self.rules_queries = RulesQueries(db_client)
        self.interpreter = RulesInterpreter(llm_client, logger)
        
        self.context_window = config.get('context_window', 1024)
        self.explanation_depth = config.get('explanation_depth', 'detailed')
        
    async def run(self, input_msg: Message, context: State) -> Result:
        """Analyze rules and provide clarifications"""
        try:
            self.logger.info("Starting rules analysis")
            
            # Extract deck information from context
            deck_cards = self._extract_deck_cards(context)
            commander = context.get('commander')
            
            if not deck_cards:
                self.logger.warning("No deck cards found for rules analysis")
                return Result.success({'rules_analysis': 'No cards to analyze'})
            
            # Identify potential rule interactions
            interactions = await self._identify_interactions(deck_cards, commander)
            
            # Get relevant rules
            relevant_rules = await self._get_relevant_rules(interactions)
            
            # Generate explanations
            explanations = await self._generate_explanations(interactions, relevant_rules)
            
            result = {
                'interactions': interactions,
                'relevant_rules': relevant_rules,
                'explanations': explanations,
                'complexity_score': self._calculate_complexity_score(interactions),
                'recommendations': await self._generate_recommendations(interactions)
            }
            
            self.logger.info(f"Rules analysis completed - {len(interactions)} interactions identified")
            return Result.success(result)
            
        except Exception as e:
            self.logger.error(f"Rules analysis failed: {e}")
            return Result.error(str(e))
    
    def _extract_deck_cards(self, context: State) -> List[Dict[str, Any]]:
        """Extract all cards from deck context"""
        cards = []
        
        # Handle case where context might be a string or invalid
        if not hasattr(context, 'get') or not callable(getattr(context, 'get', None)):
            self.logger.warning(f"Invalid context type: {type(context)}")
            return cards
        
        # Get commander
        commander = context.get('commander')
        if commander:
            if isinstance(commander, dict) and 'commanders' in commander:
                cards.extend(commander['commanders'])
            elif isinstance(commander, dict):
                cards.append(commander)
        
        # Get cards from packages
        synergy_data = context.get('synergy_search', {})
        if isinstance(synergy_data, dict):
            packages = synergy_data.get('packages', [])
            for package in packages:
                if isinstance(package, dict) and 'cards' in package:
                    cards.extend(package['cards'])
        
        # Get mana base cards
        mana_base = context.get('mana_base', {})
        if isinstance(mana_base, dict):
            if 'recommended_lands' in mana_base:
                cards.extend(mana_base['recommended_lands'])
            if 'recommended_rocks' in mana_base:
                cards.extend(mana_base['recommended_rocks'])
        
        return cards
    
    async def _identify_interactions(self, cards: List[Dict[str, Any]], 
                                   commander: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Identify potential rule interactions between cards"""
        interactions = []
        
        # Keywords that often create interactions
        interaction_keywords = [
            'enters', 'leaves', 'dies', 'sacrifice', 'destroy', 'exile',
            'whenever', 'at the beginning', 'at end of turn', 'triggered',
            'activated', 'static', 'replacement', 'prevention', 'counter',
            'target', 'choose', 'search', 'shuffle', 'draw', 'discard'
        ]
        
        # Find cards with interaction keywords
        interactive_cards = []
        for card in cards:
            oracle_text = card.get('oracle_text', '').lower()
            if any(keyword in oracle_text for keyword in interaction_keywords):
                interactive_cards.append(card)
        
        # Check for specific interaction patterns
        for i, card1 in enumerate(interactive_cards):
            for card2 in interactive_cards[i+1:]:
                interaction = self._check_card_interaction(card1, card2)
                if interaction:
                    interactions.append(interaction)
        
        # Check commander interactions
        if commander:
            for card in interactive_cards:
                interaction = self._check_card_interaction(commander, card)
                if interaction:
                    interaction['involves_commander'] = True
                    interactions.append(interaction)
        
        return interactions[:20]  # Limit to top 20 interactions
    
    def _check_card_interaction(self, card1: Dict[str, Any], 
                              card2: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Check if two cards have potential interactions"""
        
        text1 = card1.get('oracle_text', '').lower()
        text2 = card2.get('oracle_text', '').lower()
        
        # Look for common interaction patterns
        interactions = []
        
        # Triggered abilities
        if 'whenever' in text1 and any(trigger in text2 for trigger in ['enters', 'dies', 'attacks']):
            interactions.append('triggered_ability')
        
        # Sacrifice synergies
        if 'sacrifice' in text1 and 'dies' in text2:
            interactions.append('sacrifice_synergy')
        
        # Token interactions
        if 'token' in text1 and 'creature' in text2:
            interactions.append('token_synergy')
        
        # Artifact interactions
        if 'artifact' in text1 and 'artifact' in text2:
            interactions.append('artifact_synergy')
        
        # Enchantment interactions
        if 'enchantment' in text1 and 'enchantment' in text2:
            interactions.append('enchantment_synergy')
        
        if interactions:
            return {
                'card1': card1['name'],
                'card2': card2['name'],
                'interaction_types': interactions,
                'complexity': len(interactions)
            }
        
        return None
    
    async def _get_relevant_rules(self, interactions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Get relevant rules for identified interactions"""
        
        relevant_rules = []
        
        for interaction in interactions:
            interaction_types = interaction.get('interaction_types', [])
            
            for interaction_type in interaction_types:
                # Map interaction types to rule searches
                search_terms = self._get_rule_search_terms(interaction_type)
                
                # Search for relevant rules
                rules = await self.vector_store.search_similar_rules(
                    ' '.join(search_terms), 
                    top_k=3
                )
                
                for rule in rules:
                    rule['interaction_context'] = interaction_type
                    relevant_rules.append(rule)
        
        # Remove duplicates
        seen_rules = set()
        unique_rules = []
        for rule in relevant_rules:
            rule_id = rule.get('rule_number', rule.get('rule_text', ''))
            if rule_id not in seen_rules:
                seen_rules.add(rule_id)
                unique_rules.append(rule)
        
        return unique_rules[:15]  # Limit to top 15 rules
    
    def _get_rule_search_terms(self, interaction_type: str) -> List[str]:
        """Get search terms for specific interaction types"""
        
        search_terms_map = {
            'triggered_ability': ['triggered', 'ability', 'whenever', 'stack'],
            'sacrifice_synergy': ['sacrifice', 'dies', 'graveyard', 'death'],
            'token_synergy': ['token', 'create', 'copy', 'creature'],
            'artifact_synergy': ['artifact', 'equipment', 'attach'],
            'enchantment_synergy': ['enchantment', 'aura', 'enchant'],
            'enters_battlefield': ['enters', 'battlefield', 'etb'],
            'leaves_battlefield': ['leaves', 'battlefield', 'dies'],
            'combat_interaction': ['combat', 'attack', 'block', 'damage'],
            'mana_interaction': ['mana', 'cost', 'activate', 'ability']
        }
        
        return search_terms_map.get(interaction_type, [interaction_type])
    
    async def _generate_explanations(self, interactions: List[Dict[str, Any]], 
                                   rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Generate explanations for interactions using LLM"""
        
        explanations = []
        
        for interaction in interactions:
            # Find relevant rules for this interaction
            interaction_rules = [
                rule for rule in rules 
                if rule.get('interaction_context') in interaction.get('interaction_types', [])
            ]
            
            # Generate explanation
            explanation = await self.interpreter.explain_interaction(
                interaction, interaction_rules, self.explanation_depth
            )
            
            explanations.append({
                'interaction': interaction,
                'explanation': explanation,
                'relevant_rules': interaction_rules
            })
        
        return explanations
    
    def _calculate_complexity_score(self, interactions: List[Dict[str, Any]]) -> int:
        """Calculate deck complexity score based on interactions"""
        
        if not interactions:
            return 1
        
        # Base complexity from number of interactions
        base_score = min(len(interactions), 10)
        
        # Add complexity for interaction types
        complex_types = ['triggered_ability', 'replacement_effect', 'static_ability']
        complexity_bonus = sum(
            1 for interaction in interactions
            for interaction_type in interaction.get('interaction_types', [])
            if interaction_type in complex_types
        )
        
        total_score = base_score + complexity_bonus
        return min(max(total_score, 1), 10)  # Clamp to 1-10 scale
    
    async def _generate_recommendations(self, interactions: List[Dict[str, Any]]) -> List[str]:
        """Generate recommendations for handling complex interactions"""
        
        recommendations = []
        
        if len(interactions) > 10:
            recommendations.append(
                "This deck has many complex interactions. Consider using reminder cards or notes."
            )
        
        # Check for common problematic interactions
        triggered_count = sum(
            1 for interaction in interactions
            if 'triggered_ability' in interaction.get('interaction_types', [])
        )
        
        if triggered_count > 5:
            recommendations.append(
                "Multiple triggered abilities may create stack management complexity. "
                "Be prepared to carefully order triggers."
            )
        
        # Check for commander interactions
        commander_interactions = [
            interaction for interaction in interactions
            if interaction.get('involves_commander', False)
        ]
        
        if len(commander_interactions) > 3:
            recommendations.append(
                "Your commander has many interactions with other cards. "
                "Protecting your commander is especially important."
            )
        
        return recommendations
