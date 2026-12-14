"""Commander Search Agent - Finds suitable commanders based on criteria"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass
import asyncio

from utils.types import Agent, Message, State, Result
from utils.validation import validate_color_identity
from db.queries import CommanderQueries
from .schema import CommanderSearchRequest, CommanderSearchResult, CommanderCandidate


@dataclass
class CommanderSearchAgent(Agent):
    """Agent responsible for finding suitable commanders"""
    
    def __init__(self, config: Dict[str, Any], db_client, llm_client, logger):
        super().__init__(config, db_client, llm_client, logger)
        self.queries = CommanderQueries(db_client)
        self.max_results = config.get('max_results', 10)
        self.filters = config.get('filters', {})
        
    async def run(self, input_msg: Message, context: State) -> Result:
        """Find commanders matching the specified criteria"""
        try:
            self.logger.info("Starting commander search")
            
            # Parse request
            request = CommanderSearchRequest.from_message(input_msg)
            
            # Validate color identity
            if not validate_color_identity(request.colors):
                raise ValueError(f"Invalid color identity: {request.colors}")
            
            # Search for commanders
            commanders = await self._search_commanders(request)
            
            # If a specific commander was requested and found, prioritize it
            self.logger.info(f"Commander search results: {len(commanders)} commanders found")
            if commanders:
                self.logger.info(f"First commander found: {commanders[0]['name']}")
            
            if request.commander_name and commanders and len(commanders) == 1:
                # Specific commander found, use it directly without ranking
                ranked_commanders = commanders
                self.logger.info(f"✅ USING SPECIFICALLY REQUESTED COMMANDER: {commanders[0]['name']}")
            else:
                # Rank and filter results for general search
                self.logger.info(f"Aucun commandant imposé — classement des {len(commanders) if commanders else 0} candidats par popularité/stratégie")
                ranked_commanders = await self._rank_commanders(commanders, request)
            
            # Generate explanations using LLM
            explained_commanders = await self._explain_choices(ranked_commanders, request)
            
            # Convert dictionaries to CommanderCandidate objects
            commander_objects = []
            for cmd_dict in explained_commanders[:self.max_results]:
                if isinstance(cmd_dict, dict):
                    commander_objects.append(CommanderCandidate.from_db_row(cmd_dict))
                else:
                    commander_objects.append(cmd_dict)
            
            result = CommanderSearchResult(
                commanders=commander_objects,
                search_criteria=request,
                total_found=len(commanders)
            )
            
            self.logger.info(f"Found {len(explained_commanders)} suitable commanders")
            return Result.success(result.to_dict())
            
        except Exception as e:
            self.logger.error(f"Commander search failed: {e}")
            return Result.error(str(e))
    
    async def _search_commanders(self, request: CommanderSearchRequest) -> List[Dict[str, Any]]:
        """Search database for commanders matching criteria"""
        
        # Search commanders directly using SQL queries that work with existing structure
        # The SQL queries already filter for type_line LIKE '%Legendary%Creature%'
        
        # If specific commander requested, search by name first
        if request.commander_name:
            self.logger.info(f"Searching for specific commander: '{request.commander_name}'")
            commander = await self.queries.get_commander_by_name(request.commander_name)
            if commander:
                self.logger.info(f"Found specific commander: {commander['name']}")
                return [commander]  # Return as list since the method returns a single commander
            else:
                self.logger.warning(f"Specific commander '{request.commander_name}' not found in database")
        
        # Otherwise search by color identity using available method
        # Convert color string 'WUBG' to sorted array ['B','G','U','W'] to match database format
        color_array = sorted(list(request.colors)) if request.colors else []
        commanders = await self.queries.get_popular_commanders(color_array, limit=20)
        
        return commanders
    
    async def _rank_commanders(self, commanders: List[Dict[str, Any]], request: CommanderSearchRequest) -> List[Dict[str, Any]]:
        """Rank commanders based on suitability for the strategy"""
        
        # Score each commander
        for commander in commanders:
            score = 0
            
            # Strategy alignment (would use ML model in production)
            oracle_text = commander.get('oracle_text') or ''  # Handle None oracle_text
            try:
                power_val = int(commander.get('power') or 0)
            except (ValueError, TypeError):
                power_val = 0
            if request.strategy in ['aggro', 'voltron'] and power_val >= 3:
                score += 20
            elif request.strategy in ['control', 'stax'] and 'draw' in oracle_text.lower():
                score += 20
            elif request.strategy == 'combo' and 'search' in oracle_text.lower():
                score += 20
            
            # Popularity bonus
            edhrec_rank = commander.get('edhrec_rank') or 9999  # None -> 9999
            if edhrec_rank <= 100:
                score += 15
            elif edhrec_rank <= 500:
                score += 10
            elif edhrec_rank <= 1000:
                score += 5
            
            # Budget considerations
            price = float(commander.get('price_usd') or 0)  # None/Decimal -> float
            if request.budget:
                budget_ratio = price / (request.budget * 0.1)
                if budget_ratio <= 0.5:
                    score += 10
                elif budget_ratio <= 1.0:
                    score += 5
                else:
                    score -= 10
            
            commander['suitability_score'] = score
        
        # Sort by score
        return sorted(commanders, key=lambda x: x.get('suitability_score', 0), reverse=True)
    
    async def _explain_choices(self, commanders: List[Dict[str, Any]], request: CommanderSearchRequest) -> List[Dict[str, Any]]:
        """Generate explanations for commander choices using LLM (batch processing)"""
        
        explained = []
        top_commanders = commanders[:self.max_results]
        
        if not top_commanders:
            return explained
        
        # Batch process all commanders in a single LLM call
        try:
            batch_prompt = self._build_batch_explanation_prompt(top_commanders, request)
            batch_response = await self.llm_client.generate(batch_prompt, timeout=120)  # Increased timeout
            
            # Parse batch response and assign explanations
            explanations = self._parse_batch_response(batch_response, len(top_commanders))
            
            for i, commander in enumerate(top_commanders):
                commander['explanation'] = explanations[i] if i < len(explanations) else "Good commander choice for this strategy."
                commander['power_level_estimate'] = self._estimate_power_level(commander)
                explained.append(commander)
                
        except Exception as e:
            self.logger.warning(f"Batch LLM explanation failed: {e}, using fallback explanations")
            # Fallback to simple explanations
            for commander in top_commanders:
                commander['explanation'] = self._generate_simple_explanation(commander, request)
                commander['power_level_estimate'] = self._estimate_power_level(commander)
                explained.append(commander)
        
        return explained
    
    def _build_batch_explanation_prompt(self, commanders: List[Dict[str, Any]], request: CommanderSearchRequest) -> str:
        """Build a single prompt for multiple commanders"""
        strategy = request.strategy
        colors = request.colors
        budget = request.budget
        
        prompt = f"""
        Explain why each of these commanders is suitable for a {strategy} deck in {colors} colors.
        Budget: ${budget if budget else 'No limit'}
        
        For each commander, provide a concise explanation (1-2 sentences) covering:
        1. How this commander supports the {strategy} strategy
        2. Key synergies or abilities
        
        Format your response as:
        1. [Commander Name]: [Explanation]
        2. [Commander Name]: [Explanation]
        ...
        
        Commanders to analyze:
        """
        
        for i, commander in enumerate(commanders, 1):
            name = commander.get('name', 'Unknown')
            mana_cost = commander.get('mana_cost', 'Unknown')
            oracle_text = commander.get('oracle_text', 'No text')[:200]  # Truncate for efficiency
            power = commander.get('power', '?')
            toughness = commander.get('toughness', '?')
            
            prompt += f"""
        {i}. {name}
           - Mana Cost: {mana_cost}
           - Power/Toughness: {power}/{toughness}
           - Oracle Text: {oracle_text}
        """
        
        return prompt
    
    def _parse_batch_response(self, response: str, expected_count: int) -> List[str]:
        """Parse batch LLM response into individual explanations"""
        explanations = []
        
        # Split response by numbered lines
        lines = response.split('\n')
        current_explanation = ""
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # Check if line starts with a number (new commander)
            if line and line[0].isdigit() and ':' in line:
                if current_explanation:
                    explanations.append(current_explanation.strip())
                # Extract explanation after the colon
                current_explanation = line.split(':', 1)[1].strip()
            else:
                # Continuation of current explanation
                current_explanation += " " + line
        
        # Add the last explanation
        if current_explanation:
            explanations.append(current_explanation.strip())
        
        # Ensure we have enough explanations
        while len(explanations) < expected_count:
            explanations.append("Suitable commander for this strategy.")
        
        return explanations[:expected_count]
    
    def _generate_simple_explanation(self, commander: Dict[str, Any], request: CommanderSearchRequest) -> str:
        """Generate a simple rule-based explanation without LLM"""
        name = commander.get('name', 'Unknown')
        strategy = request.strategy
        colors = request.colors
        
        # Simple template-based explanation
        explanation = f"{name} is a suitable commander for {strategy} strategy in {colors} colors."
        
        # Add strategy-specific notes
        oracle_text = (commander.get('oracle_text') or '').lower()
        if strategy == 'chaos' and any(word in oracle_text for word in ['random', 'flip', 'choose', 'each player']):
            explanation += " This commander supports chaotic effects and unpredictable gameplay."
        elif strategy == 'ramp' and any(word in oracle_text for word in ['land', 'mana', 'search']):
            explanation += " This commander provides mana acceleration and land synergies."
        elif strategy == 'control' and any(word in oracle_text for word in ['counter', 'draw', 'return']):
            explanation += " This commander offers card advantage and control elements."
        else:
            explanation += f" This commander provides good value and synergy for {strategy} decks."
        
        return explanation
    
    def _build_explanation_prompt(self, context: Dict[str, Any]) -> str:
        """Build prompt for commander explanation"""
        commander = context['commander']
        request = context['request']
        
        return f"""
        Explain why {commander['name']} is a good commander choice for a {request['strategy']} deck in {request['colors']} colors.
        
        Commander details:
        - Name: {commander['name']}
        - Mana Cost: {commander.get('mana_cost', 'Unknown')}
        - Type: {commander.get('type_line', 'Unknown')}
        - Oracle Text: {commander.get('oracle_text', 'No text')}
        - Power/Toughness: {commander.get('power', '?')}/{commander.get('toughness', '?')}
        
        Strategy: {request['strategy']}
        Budget: ${request.get('budget', 'No limit')}
        
        Provide a concise explanation (2-3 sentences) covering:
        1. How this commander supports the chosen strategy
        2. Key synergies or abilities that make it effective
        3. Budget considerations if relevant
        """
    
    def _estimate_power_level(self, commander: Dict[str, Any]) -> int:
        """Estimate commander power level (1-10 scale)"""
        # Simplified power level estimation
        base_power = 5
        
        # Adjust based on EDHREC rank
        edhrec_rank = commander.get('edhrec_rank', 9999)
        if edhrec_rank <= 50:
            base_power += 2
        elif edhrec_rank <= 200:
            base_power += 1
        elif edhrec_rank >= 2000:
            base_power -= 1
        
        # Adjust based on mana cost
        cmc = commander.get('cmc', 4)
        if cmc <= 2:
            base_power += 1
        elif cmc >= 6:
            base_power -= 1
        
        # Adjust based on abilities (simplified)
        oracle_text = commander.get('oracle_text') or ''  # Handle None case properly
        oracle_text = oracle_text.lower() if oracle_text else ''
        if any(keyword in oracle_text for keyword in ['draw', 'search', 'tutor']):
            base_power += 1
        if any(keyword in oracle_text for keyword in ['protection', 'indestructible', 'hexproof']):
            base_power += 1
        
        return max(1, min(10, base_power))
