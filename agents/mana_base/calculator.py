"""Mana Base Calculator - Mathematical calculations for optimal mana bases"""

from typing import Dict, Any, List, Optional
import math
from collections import Counter


class ManaBaseCalculator:
    """Calculates optimal mana base using mathematical models"""
    
    def __init__(self, config: Dict[str, Any], logger):
        self.config = config
        self.logger = logger
        self.calculation_method = config.get('calculation_method', 'hypergeometric')
        self.target_consistency = config.get('target_consistency', 0.9)
    
    def analyze_color_requirements(self, cards: List[Dict[str, Any]], 
                                 commander: Optional[Dict[str, Any]], 
                                 colors: str) -> Dict[str, Any]:
        """Analyze color requirements across the deck"""
        
        color_counts = Counter()
        total_cards = 0
        
        # Analyze commander
        if commander:
            commander_colors = commander.get('color_identity', '')
            for color in commander_colors:
                color_counts[color] += 1
            total_cards += 1
        
        # Analyze deck cards
        for card in cards:
            card_colors = card.get('color_identity', '')
            for color in card_colors:
                color_counts[color] += 1
            total_cards += 1
        
        # Calculate percentages
        color_percentages = {}
        for color in colors:
            color_percentages[color] = color_counts.get(color, 0) / total_cards if total_cards > 0 else 0
        
        return {
            'color_counts': dict(color_counts),
            'color_percentages': color_percentages,
            'total_cards': total_cards,
            'dominant_colors': self._identify_dominant_colors(color_percentages)
        }
    
    def analyze_mana_curve(self, cards: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze mana curve to determine land needs"""
        
        curve = Counter()
        total_cards = 0
        
        for card in cards:
            # Skip lands
            if 'Land' in card.get('type_line', ''):
                continue
            
            cmc = card.get('cmc', 0)
            curve[cmc] += 1
            total_cards += 1
        
        if total_cards == 0:
            return {'average_cmc': 0, 'curve': {}, 'early_game_ratio': 0}
        
        # Calculate statistics
        total_cmc = sum(cmc * count for cmc, count in curve.items())
        average_cmc = total_cmc / total_cards
        
        # Early game cards (CMC 0-2)
        early_game = sum(curve.get(i, 0) for i in range(0, 3))
        early_game_ratio = early_game / total_cards
        
        return {
            'average_cmc': round(average_cmc, 2),
            'curve': dict(curve),
            'early_game_ratio': round(early_game_ratio, 2),
            'total_nonland_cards': total_cards
        }
    
    def calculate_pip_requirements(self, cards: List[Dict[str, Any]], 
                                 commander: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate color pip requirements for early turns"""
        
        pip_requirements = {
            'turn_1': Counter(),
            'turn_2': Counter(),
            'turn_3': Counter(),
            'turn_4_plus': Counter()
        }
        
        # Analyze commander
        if commander:
            cmc = commander.get('cmc', 0)
            mana_cost = commander.get('mana_cost', '')
            pips = self._extract_color_pips(mana_cost)
            
            turn_key = self._cmc_to_turn_key(cmc)
            for color, count in pips.items():
                pip_requirements[turn_key][color] += count
        
        # Analyze deck cards
        for card in cards:
            if 'Land' in card.get('type_line', ''):
                continue
            
            cmc = card.get('cmc', 0)
            mana_cost = card.get('mana_cost', '')
            pips = self._extract_color_pips(mana_cost)
            
            turn_key = self._cmc_to_turn_key(cmc)
            for color, count in pips.items():
                pip_requirements[turn_key][color] += count
        
        return {turn: dict(counter) for turn, counter in pip_requirements.items()}
    
    def calculate_optimal_land_count(self, nonland_count: int, 
                                   curve_analysis: Dict[str, Any], 
                                   strategy: str) -> int:
        """Calculate optimal number of lands"""
        
        # Base calculation: Frank Karsten's formula
        # Lands = 60 - (nonland cards * adjustment factor)
        
        base_lands = 99 - nonland_count
        
        # Adjust based on average CMC
        avg_cmc = curve_analysis.get('average_cmc', 3.5)
        
        if avg_cmc <= 2.5:
            # Low curve, can run fewer lands
            base_lands -= 2
        elif avg_cmc >= 4.5:
            # High curve, need more lands
            base_lands += 2
        
        # Strategy adjustments
        strategy_adjustments = {
            'aggro': -2,
            'combo': -1,
            'control': +2,
            'ramp': +1,
            'midrange': 0
        }
        
        adjustment = strategy_adjustments.get(strategy, 0)
        base_lands += adjustment
        
        # Clamp to reasonable range
        return max(32, min(42, base_lands))
    
    def calculate_color_sources_needed(self, color: str, pip_requirements: Dict[str, Any], 
                                     target_consistency: float = 0.9) -> int:
        """Calculate minimum sources needed for a color using hypergeometric distribution"""
        
        # Find the highest pip requirement for this color in early turns
        max_pips = 0
        critical_turn = 1
        
        for turn, pips in pip_requirements.items():
            if turn == 'turn_4_plus':
                continue
            
            color_pips = pips.get(color, 0)
            if color_pips > max_pips:
                max_pips = color_pips
                critical_turn = int(turn.split('_')[1])
        
        if max_pips == 0:
            return 0
        
        # Use hypergeometric distribution to calculate sources needed
        # We want P(X >= max_pips) >= target_consistency by turn critical_turn
        
        # Simplified calculation (Frank Karsten's approximation)
        # For turn T, drawing T+6 cards (7 opening + T-1 draws)
        cards_seen = critical_turn + 6
        
        # Calculate sources needed
        sources_needed = self._hypergeometric_sources(
            max_pips, cards_seen, target_consistency
        )
        
        return sources_needed
    
    def calculate_consistency(self, lands: List[Dict[str, Any]], 
                            rocks: List[Dict[str, Any]], 
                            mana_requirements: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate mana base consistency"""
        
        # Count sources by color
        color_sources = Counter()
        
        # Count land sources
        for land in lands:
            land_colors = land.get('color_identity', '')
            if not land_colors:  # Colorless lands that produce any color
                land_name = land.get('name', '').lower()
                if any(name in land_name for name in ['command tower', 'city of brass', 'exotic orchard']):
                    # Assume these produce all colors in the deck
                    for color in mana_requirements['color_requirements']['color_counts'].keys():
                        color_sources[color] += 1
            else:
                for color in land_colors:
                    color_sources[color] += 1
        
        # Count rock sources (most rocks are colorless but produce any color)
        colorless_rocks = len(rocks)
        for color in mana_requirements['color_requirements']['color_counts'].keys():
            color_sources[color] += colorless_rocks
        
        # Calculate consistency for each color
        pip_requirements = mana_requirements['pip_requirements']
        consistency_by_color = {}
        
        for color in mana_requirements['color_requirements']['color_counts'].keys():
            sources = color_sources.get(color, 0)
            required = self.calculate_color_sources_needed(color, pip_requirements)
            
            consistency = min(1.0, sources / max(1, required))
            consistency_by_color[color] = {
                'sources': sources,
                'required': required,
                'consistency': round(consistency, 3)
            }
        
        # Overall consistency is the minimum
        overall_consistency = min(
            data['consistency'] for data in consistency_by_color.values()
        ) if consistency_by_color else 1.0
        
        return {
            'overall_consistency': round(overall_consistency, 3),
            'by_color': consistency_by_color,
            'total_sources': sum(color_sources.values()) // len(color_sources) if color_sources else 0
        }
    
    def _identify_dominant_colors(self, color_percentages: Dict[str, float]) -> List[str]:
        """Identify dominant colors in the deck"""
        
        # Sort colors by percentage
        sorted_colors = sorted(
            color_percentages.items(), 
            key=lambda x: x[1], 
            reverse=True
        )
        
        # Colors with >20% representation are considered dominant
        dominant = [color for color, percentage in sorted_colors if percentage > 0.2]
        
        # Always include at least the top color if any cards exist
        if sorted_colors and not dominant:
            dominant = [sorted_colors[0][0]]
        
        return dominant
    
    def _extract_color_pips(self, mana_cost: str) -> Counter:
        """Extract color pip requirements from mana cost"""
        
        pips = Counter()
        
        if not mana_cost:
            return pips
        
        # Simple extraction - count each color symbol
        # This is simplified; real implementation would parse {W}{U}{B}{R}{G} properly
        for color in 'WUBRG':
            pips[color] = mana_cost.count(color)
        
        return pips
    
    def _cmc_to_turn_key(self, cmc: int) -> str:
        """Convert CMC to turn key for pip analysis"""
        
        if cmc <= 1:
            return 'turn_1'
        elif cmc <= 2:
            return 'turn_2'
        elif cmc <= 3:
            return 'turn_3'
        else:
            return 'turn_4_plus'
    
    def _hypergeometric_sources(self, pips_needed: int, cards_seen: int, 
                              target_probability: float) -> int:
        """Calculate sources needed using hypergeometric distribution"""
        
        # Simplified Frank Karsten approximation
        # For more accuracy, would implement full hypergeometric calculation
        
        deck_size = 99  # Commander deck without commander
        
        # Binary search for minimum sources
        min_sources = pips_needed
        max_sources = deck_size
        
        while min_sources < max_sources:
            sources = (min_sources + max_sources) // 2
            
            # Approximate probability of getting enough sources
            # P(X >= pips_needed) where X ~ Hypergeometric(deck_size, sources, cards_seen)
            probability = self._approximate_hypergeometric_probability(
                deck_size, sources, cards_seen, pips_needed
            )
            
            if probability >= target_probability:
                max_sources = sources
            else:
                min_sources = sources + 1
        
        return min_sources
    
    def _approximate_hypergeometric_probability(self, deck_size: int, sources: int, 
                                              cards_seen: int, pips_needed: int) -> float:
        """Approximate hypergeometric probability"""
        
        # Use normal approximation for large numbers
        # Mean = cards_seen * sources / deck_size
        # Variance = cards_seen * (sources/deck_size) * (1 - sources/deck_size) * (deck_size - cards_seen) / (deck_size - 1)
        
        mean = cards_seen * sources / deck_size
        
        if mean < pips_needed:
            return 0.0
        
        # Simplified approximation - in practice would use more sophisticated methods
        return min(1.0, mean / pips_needed)
    
    def suggest_mana_base_improvements(self, current_lands: List[Dict[str, Any]], 
                                     mana_requirements: Dict[str, Any], 
                                     budget: Optional[int]) -> List[str]:
        """Suggest improvements to current mana base"""
        
        suggestions = []
        
        # Analyze current consistency
        consistency = self.calculate_consistency(current_lands, [], mana_requirements)
        
        if consistency['overall_consistency'] < 0.8:
            suggestions.append("Mana base consistency is below 80% - consider adding more color sources")
        
        # Check for basic land ratio
        basic_count = sum(1 for land in current_lands if 'Basic' in land.get('type_line', ''))
        total_lands = len(current_lands)
        
        if basic_count / total_lands < 0.2:
            suggestions.append("Consider adding more basic lands for consistency")
        elif basic_count / total_lands > 0.6:
            suggestions.append("High basic land count - consider upgrading to dual lands")
        
        # Budget-specific suggestions
        if budget and budget >= 200:
            suggestions.append("Budget allows for premium dual lands (fetches, shocks)")
        elif budget and budget <= 50:
            suggestions.append("Focus on budget-friendly fixing like Terramorphic Expanse")
        
        return suggestions
