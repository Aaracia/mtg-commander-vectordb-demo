"""Metrics Calculator - Statistical analysis and deck performance metrics"""

from typing import Dict, Any, List, Optional
import statistics
from collections import Counter


class MetricsCalculator:
    """Calculates various deck performance metrics"""
    
    def __init__(self, config: Dict[str, Any], logger):
        self.config = config
        self.logger = logger
    
    def calculate_mana_curve(self, cards: List[Dict[str, Any]]) -> Dict[int, int]:
        """Calculate mana curve distribution"""
        curve = {}
        
        for card in cards:
            # Skip lands for mana curve
            if 'Land' in card.get('type_line', ''):
                continue
            
            cmc = card.get('cmc', 0)
            curve[cmc] = curve.get(cmc, 0) + 1
        
        return curve
    
    def calculate_cmc_distribution(self, cards: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate CMC distribution statistics"""
        cmcs = []
        
        for card in cards:
            # Skip lands
            if 'Land' in card.get('type_line', ''):
                continue
            
            cmcs.append(card.get('cmc', 0))
        
        if not cmcs:
            return {'average': 0, 'median': 0, 'mode': 0, 'std_dev': 0}
        
        return {
            'average': round(statistics.mean(cmcs), 2),
            'median': statistics.median(cmcs),
            'mode': statistics.mode(cmcs) if cmcs else 0,
            'std_dev': round(statistics.stdev(cmcs) if len(cmcs) > 1 else 0, 2),
            'min': min(cmcs),
            'max': max(cmcs)
        }
    
    def calculate_type_distribution(self, cards: List[Dict[str, Any]]) -> Dict[str, int]:
        """Calculate card type distribution"""
        types = {}
        
        for card in cards:
            type_line = card.get('type_line', '')
            
            # Extract primary type
            if '—' in type_line:
                primary_type = type_line.split('—')[0].strip()
            else:
                primary_type = type_line
            
            # Handle multiple types (e.g., "Artifact Creature")
            type_parts = primary_type.split()
            for type_part in type_parts:
                types[type_part] = types.get(type_part, 0) + 1
        
        return types
    
    def calculate_synergy_score(self, cards: List[Dict[str, Any]], 
                              commander: Optional[Dict[str, Any]], 
                              packages: List[Dict[str, Any]]) -> float:
        """Calculate overall deck synergy score"""
        
        if not cards:
            return 0.0
        
        total_synergy = 0.0
        synergy_count = 0
        
        # Commander synergy
        if commander:
            commander_synergy = self._calculate_commander_synergy(cards, commander)
            total_synergy += commander_synergy
            synergy_count += 1
        
        # Package synergy
        for package in packages:
            package_cards = package.get('cards', [])
            if package_cards:
                package_synergy = self._calculate_package_synergy(package_cards)
                total_synergy += package_synergy
                synergy_count += 1
        
        # Cross-package synergy
        if len(packages) > 1:
            cross_synergy = self._calculate_cross_package_synergy(packages)
            total_synergy += cross_synergy
            synergy_count += 1
        
        return total_synergy / synergy_count if synergy_count > 0 else 0.0
    
    def _calculate_commander_synergy(self, cards: List[Dict[str, Any]], 
                                   commander: Dict[str, Any]) -> float:
        """Calculate synergy between commander and deck"""
        
        commander_text = commander.get('oracle_text', '').lower()
        commander_types = commander.get('type_line', '').lower()
        
        synergy_score = 0.0
        card_count = 0
        
        # Extract commander keywords
        commander_keywords = self._extract_keywords(commander_text)
        
        for card in cards:
            card_text = card.get('oracle_text', '').lower()
            card_types = card.get('type_line', '').lower()
            
            # Check for keyword synergies
            card_keywords = self._extract_keywords(card_text)
            shared_keywords = set(commander_keywords) & set(card_keywords)
            
            if shared_keywords:
                synergy_score += len(shared_keywords) * 0.1
            
            # Check for type synergies
            if any(t in card_types for t in commander_types.split()):
                synergy_score += 0.2
            
            # Check for direct name references
            if commander.get('name', '').lower() in card_text:
                synergy_score += 0.5
            
            card_count += 1
        
        return min(1.0, synergy_score / card_count) if card_count > 0 else 0.0
    
    def _calculate_package_synergy(self, package_cards: List[Dict[str, Any]]) -> float:
        """Calculate internal synergy within a package"""
        
        if len(package_cards) < 2:
            return 0.5  # Neutral score for single cards
        
        synergy_score = 0.0
        comparisons = 0
        
        for i, card1 in enumerate(package_cards):
            for card2 in package_cards[i+1:]:
                synergy = self._calculate_card_pair_synergy(card1, card2)
                synergy_score += synergy
                comparisons += 1
        
        return synergy_score / comparisons if comparisons > 0 else 0.0
    
    def _calculate_cross_package_synergy(self, packages: List[Dict[str, Any]]) -> float:
        """Calculate synergy between different packages"""
        
        if len(packages) < 2:
            return 0.0
        
        synergy_score = 0.0
        comparisons = 0
        
        for i, package1 in enumerate(packages):
            for package2 in packages[i+1:]:
                package_synergy = self._calculate_package_pair_synergy(package1, package2)
                synergy_score += package_synergy
                comparisons += 1
        
        return synergy_score / comparisons if comparisons > 0 else 0.0
    
    def _calculate_card_pair_synergy(self, card1: Dict[str, Any], 
                                   card2: Dict[str, Any]) -> float:
        """Calculate synergy between two cards"""
        
        text1 = card1.get('oracle_text', '').lower()
        text2 = card2.get('oracle_text', '').lower()
        
        synergy = 0.0
        
        # Keyword synergies
        keywords1 = self._extract_keywords(text1)
        keywords2 = self._extract_keywords(text2)
        shared_keywords = set(keywords1) & set(keywords2)
        
        synergy += len(shared_keywords) * 0.1
        
        # Type synergies
        type1 = card1.get('type_line', '').lower()
        type2 = card2.get('type_line', '').lower()
        
        if any(t in type2 for t in type1.split()) or any(t in type1 for t in type2.split()):
            synergy += 0.2
        
        # Mechanical synergies
        if 'sacrifice' in text1 and 'dies' in text2:
            synergy += 0.3
        if 'token' in text1 and 'creature' in text2:
            synergy += 0.2
        if 'artifact' in text1 and 'artifact' in text2:
            synergy += 0.2
        
        return min(1.0, synergy)
    
    def _calculate_package_pair_synergy(self, package1: Dict[str, Any], 
                                      package2: Dict[str, Any]) -> float:
        """Calculate synergy between two packages"""
        
        type1 = package1.get('type', '')
        type2 = package2.get('type', '')
        
        # Define package synergies
        synergy_map = {
            ('ramp', 'wincons'): 0.8,
            ('draw', 'wincons'): 0.7,
            ('protection', 'wincons'): 0.6,
            ('ramp', 'draw'): 0.5,
            ('removal', 'protection'): 0.4,
            ('utility', 'wincons'): 0.3
        }
        
        # Check both directions
        synergy = synergy_map.get((type1, type2), 0.0)
        if synergy == 0.0:
            synergy = synergy_map.get((type2, type1), 0.0)
        
        return synergy
    
    def _extract_keywords(self, text: str) -> List[str]:
        """Extract relevant keywords from card text"""
        
        keywords = []
        
        # Common MTG keywords
        mtg_keywords = [
            'flying', 'trample', 'haste', 'vigilance', 'lifelink', 'deathtouch',
            'first strike', 'double strike', 'hexproof', 'indestructible',
            'flash', 'defender', 'reach', 'menace', 'prowess', 'scry',
            'draw', 'search', 'tutor', 'sacrifice', 'destroy', 'exile',
            'counter', 'token', 'enters', 'dies', 'whenever', 'triggered'
        ]
        
        for keyword in mtg_keywords:
            if keyword in text:
                keywords.append(keyword)
        
        return keywords
    
    def estimate_power_level(self, deck_info: Dict[str, Any]) -> Dict[str, Any]:
        """Estimate deck power level on 1-10 scale"""
        
        base_power = 5
        factors = []
        
        # Commander power
        commander = deck_info.get('commander')
        if commander:
            edhrec_rank = commander.get('edhrec_rank', 9999)
            if edhrec_rank <= 100:
                base_power += 2
                factors.append("Top-tier commander (+2)")
            elif edhrec_rank <= 500:
                base_power += 1
                factors.append("High-tier commander (+1)")
            elif edhrec_rank >= 2000:
                base_power -= 1
                factors.append("Lower-tier commander (-1)")
        
        # Budget impact
        budget = deck_info.get('budget')
        if budget:
            if budget >= 500:
                base_power += 1
                factors.append("High budget (+1)")
            elif budget <= 100:
                base_power -= 1
                factors.append("Budget constraints (-1)")
        
        # Strategy impact
        strategy = deck_info.get('strategy', '').lower()
        if strategy in ['combo', 'stax']:
            base_power += 1
            factors.append(f"{strategy.title()} strategy (+1)")
        elif strategy in ['group_hug', 'tribal']:
            base_power -= 1
            factors.append(f"{strategy.title()} strategy (-1)")
        
        final_power = max(1, min(10, base_power))
        
        return {
            'power_level': final_power,
            'base_power': 5,
            'factors': factors,
            'confidence': 0.7  # Medium confidence without full analysis
        }
    
    def calculate_consistency_score(self, cards: List[Dict[str, Any]]) -> float:
        """Calculate deck consistency score"""
        
        if not cards:
            return 0.0
        
        # Count functional categories
        categories = {
            'ramp': 0,
            'draw': 0,
            'removal': 0,
            'threats': 0
        }
        
        for card in cards:
            oracle_text = card.get('oracle_text', '').lower()
            type_line = card.get('type_line', '').lower()
            
            # Categorize cards
            if any(keyword in oracle_text for keyword in ['mana', 'ramp', 'land']):
                categories['ramp'] += 1
            if any(keyword in oracle_text for keyword in ['draw', 'card']):
                categories['draw'] += 1
            if any(keyword in oracle_text for keyword in ['destroy', 'exile', 'counter']):
                categories['removal'] += 1
            if 'creature' in type_line and card.get('power', 0) and card.get('power') >= 2:
                categories['threats'] += 1
        
        # Calculate consistency based on category distribution
        total_cards = len(cards)
        consistency = 0.0
        
        for category, count in categories.items():
            ratio = count / total_cards
            # Optimal ratios vary by category
            if category == 'ramp' and 0.08 <= ratio <= 0.15:
                consistency += 0.25
            elif category == 'draw' and 0.08 <= ratio <= 0.12:
                consistency += 0.25
            elif category == 'removal' and 0.08 <= ratio <= 0.15:
                consistency += 0.25
            elif category == 'threats' and 0.20 <= ratio <= 0.40:
                consistency += 0.25
        
        return consistency
    
    def calculate_interaction_density(self, cards: List[Dict[str, Any]]) -> float:
        """Calculate interaction density (removal, counterspells, etc.)"""
        
        if not cards:
            return 0.0
        
        interaction_count = 0
        
        for card in cards:
            oracle_text = card.get('oracle_text', '').lower()
            
            # Count interaction effects
            if any(keyword in oracle_text for keyword in [
                'destroy', 'exile', 'counter', 'bounce', 'return',
                'tap', 'untap', 'prevent', 'redirect'
            ]):
                interaction_count += 1
        
        return interaction_count / len(cards)
