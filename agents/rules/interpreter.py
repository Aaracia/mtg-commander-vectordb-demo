"""Rules Interpreter - LLM-powered rules explanation and interaction analysis"""

from typing import Dict, Any, List, Optional
import asyncio


class RulesInterpreter:
    """Interprets MTG rules and card interactions using LLM"""
    
    def __init__(self, llm_client, logger):
        self.llm_client = llm_client
        self.logger = logger
    
    async def explain_interaction(self, interaction: Dict[str, Any], 
                                relevant_rules: List[Dict[str, Any]], 
                                depth: str = 'detailed') -> str:
        """Explain a card interaction using relevant rules"""
        
        card1 = interaction.get('card1', 'Unknown')
        card2 = interaction.get('card2', 'Unknown')
        interaction_types = interaction.get('interaction_types', [])
        
        # Build context for LLM
        rules_context = ""
        if relevant_rules:
            rules_context = "\n\nRelevant Rules:\n"
            for rule in relevant_rules[:3]:  # Top 3 most relevant
                rules_context += f"- {rule.get('rule_number', '')}: {rule.get('rule_text', '')}\n"
        
        prompt = f"""
        Explain the interaction between these Magic: The Gathering cards:
        
        Card 1: {card1}
        Card 2: {card2}
        Interaction Types: {', '.join(interaction_types)}
        
        {rules_context}
        
        Provide a {depth} explanation covering:
        1. How these cards interact
        2. The timing of any triggered abilities
        3. Any important rules considerations
        4. Practical gameplay implications
        
        Keep the explanation clear and concise for players.
        """
        
        try:
            explanation = await self.llm_client.generate(prompt)
            return explanation.strip()
        except Exception as e:
            self.logger.error(f"Failed to generate interaction explanation: {e}")
            return f"Unable to explain interaction between {card1} and {card2}"
    
    async def explain_complex_interaction(self, cards: List[Dict[str, Any]], 
                                        scenario: str) -> str:
        """Explain complex multi-card interactions"""
        
        card_names = [card.get('name', 'Unknown') for card in cards]
        
        prompt = f"""
        Explain this complex Magic: The Gathering interaction:
        
        Cards involved: {', '.join(card_names)}
        Scenario: {scenario}
        
        Provide a step-by-step explanation of:
        1. The order of events
        2. Which abilities trigger and when
        3. How the stack resolves
        4. The final game state
        
        Make this explanation clear for players to understand.
        """
        
        try:
            explanation = await self.llm_client.generate(prompt)
            return explanation.strip()
        except Exception as e:
            self.logger.error(f"Failed to explain complex interaction: {e}")
            return "Unable to explain this complex interaction"
    
    async def clarify_timing_issue(self, situation: str) -> str:
        """Clarify timing and priority issues"""
        
        prompt = f"""
        Clarify this Magic: The Gathering timing/priority situation:
        
        Situation: {situation}
        
        Explain:
        1. Who has priority when
        2. What actions can be taken
        3. How the stack works in this situation
        4. The correct sequence of events
        
        Provide a clear, rules-accurate explanation.
        """
        
        try:
            explanation = await self.llm_client.generate(prompt)
            return explanation.strip()
        except Exception as e:
            self.logger.error(f"Failed to clarify timing issue: {e}")
            return "Unable to clarify this timing issue"
