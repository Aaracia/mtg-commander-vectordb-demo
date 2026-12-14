"""Commander Synergy Analyzer - Analyzes commander effects for targeted deck building"""

from typing import Dict, Any, List, Tuple
import re

class CommanderSynergyAnalyzer:
    """Analyzes commander text to extract synergy requirements and deck building priorities"""
    
    def __init__(self, logger):
        self.logger = logger
        
    def analyze_commander(self, commander: Dict[str, Any]) -> Dict[str, Any]:
        """Comprehensive commander analysis for synergy-focused deck building"""
        
        commander_name = commander.get('name', '').lower()
        commander_text = commander.get('oracle_text', '').lower()
        commander_colors = commander.get('color_identity', [])
        
        analysis = {
            'synergy_keywords': [],
            'priority_card_types': [],
            'mana_requirements': [],
            'deck_strategy': '',
            'balance_requirements': {},
            'specific_synergies': []
        }
        
        # Specific commander analysis
        if 'jodah' in commander_name and 'unifier' in commander_name:
            analysis.update(self._analyze_jodah_unifier(commander_text))
        elif 'atraxa' in commander_name:
            analysis.update(self._analyze_atraxa(commander_text))
        elif 'edgar' in commander_name:
            analysis.update(self._analyze_edgar_markov(commander_text))
        else:
            # Generic analysis for unknown commanders
            analysis.update(self._analyze_generic_commander(commander_text))
        
        # Add color-based requirements
        analysis['mana_requirements'].extend(self._analyze_color_requirements(commander_colors))
        
        self.logger.info(f"Commander analysis complete: {len(analysis['synergy_keywords'])} synergies identified")
        return analysis
    
    def _analyze_jodah_unifier(self, text: str) -> Dict[str, Any]:
        """Specific analysis for Jodah, the Unifier"""
        return {
            'synergy_keywords': ['legendary', 'legendary spell', 'copy', 'multicolor', 'five color'],
            'priority_card_types': ['legendary creature', 'legendary artifact', 'legendary enchantment', 
                                  'legendary planeswalker', 'legendary sorcery', 'legendary instant'],
            'mana_requirements': ['five color mana', 'mana fixing', 'multicolor lands'],
            'deck_strategy': 'legendary spells with copy synergy',
            'balance_requirements': {
                'legendary_spells_min': 30,  # At least 30 legendary spells to trigger ability
                'mana_fixing_min': 15,       # Strong mana base for 5-color requirement
                'instant_sorcery_max': 20    # Limit non-permanent spells
            },
            'specific_synergies': [
                'cards that reduce mana costs',
                'cards that provide WUBRG mana',
                'cards that benefit from being copied',
                'legendary permanents with ETB effects'
            ]
        }
    
    def _analyze_atraxa(self, text: str) -> Dict[str, Any]:
        """Analysis for Atraxa, Praetors' Voice"""
        return {
            'synergy_keywords': ['counter', 'proliferate', 'planeswalker', '+1/+1 counter'],
            'priority_card_types': ['planeswalker', 'creature with counters', 'artifact with counters'],
            'mana_requirements': ['four color mana'],
            'deck_strategy': 'counter proliferation and planeswalker synergy',
            'balance_requirements': {
                'planeswalkers_min': 8,
                'counter_cards_min': 20,
                'proliferate_cards_min': 5
            },
            'specific_synergies': ['proliferate', 'counter manipulation', 'planeswalker support']
        }
    
    def _analyze_edgar_markov(self, text: str) -> Dict[str, Any]:
        """Analysis for Edgar Markov"""
        return {
            'synergy_keywords': ['vampire', 'tribal', 'token', 'lifegain'],
            'priority_card_types': ['vampire creature', 'vampire tribal support'],
            'mana_requirements': ['three color mana'],
            'deck_strategy': 'vampire tribal aggro',
            'balance_requirements': {
                'vampires_min': 25,
                'tribal_support_min': 10,
                'token_generators_min': 5
            },
            'specific_synergies': ['vampire tribal', 'token generation', 'aggressive creatures']
        }
    
    def _analyze_generic_commander(self, text: str) -> Dict[str, Any]:
        """Generic analysis for unknown commanders"""
        synergies = []
        card_types = []
        strategy = 'generic'
        
        # Look for common patterns
        if 'artifact' in text:
            synergies.extend(['artifact', 'artifact synergy'])
            card_types.append('artifact')
        if 'enchantment' in text:
            synergies.extend(['enchantment', 'enchantment synergy'])
            card_types.append('enchantment')
        if 'creature' in text:
            synergies.extend(['creature', 'creature synergy'])
            card_types.append('creature')
        if 'instant' in text or 'sorcery' in text:
            synergies.extend(['instant', 'sorcery', 'spellslinger'])
            card_types.extend(['instant', 'sorcery'])
            strategy = 'spellslinger'
        if 'token' in text:
            synergies.extend(['token', 'token generation'])
        if 'counter' in text:
            synergies.extend(['counter', '+1/+1 counter'])
        
        return {
            'synergy_keywords': synergies,
            'priority_card_types': card_types,
            'mana_requirements': [],
            'deck_strategy': strategy,
            'balance_requirements': {},
            'specific_synergies': synergies
        }
    
    def _analyze_color_requirements(self, colors: List[str]) -> List[str]:
        """Analyze mana requirements based on color identity"""
        requirements = []
        
        if len(colors) >= 4:
            requirements.extend(['multicolor lands', 'mana fixing', 'five color mana'])
        elif len(colors) == 3:
            requirements.extend(['three color mana', 'mana fixing'])
        elif len(colors) == 2:
            requirements.extend(['dual lands', 'two color mana'])
        
        return requirements
    
    def get_synergy_score(self, card: Dict[str, Any], commander_analysis: Dict[str, Any]) -> float:
        """Calculate synergy score between a card and commander analysis"""
        
        card_text = (card.get('oracle_text', '') + ' ' + card.get('type_line', '')).lower()
        card_name = card.get('name', '').lower()
        
        score = 0.0
        
        # Check for synergy keywords
        for keyword in commander_analysis.get('synergy_keywords', []):
            if keyword in card_text or keyword in card_name:
                score += 2.0
        
        # Check for priority card types
        for card_type in commander_analysis.get('priority_card_types', []):
            if card_type in card_text:
                score += 3.0
        
        # Check for specific synergies
        for synergy in commander_analysis.get('specific_synergies', []):
            if synergy in card_text:
                score += 1.5
        
        # Check for mana requirements
        for mana_req in commander_analysis.get('mana_requirements', []):
            if mana_req in card_text:
                score += 1.0
        
        return score
    
    def validate_deck_balance(self, cards: List[Dict[str, Any]], commander_analysis: Dict[str, Any]) -> Dict[str, Any]:
        """Validate deck balance against commander requirements"""
        
        balance_report = {
            'meets_requirements': True,
            'issues': [],
            'recommendations': [],
            'type_distribution': {}
        }
        
        # Count card types
        type_counts = {}
        legendary_count = 0
        
        for card in cards:
            type_line = card.get('type_line', '').lower()
            
            # Count basic types
            if 'creature' in type_line:
                type_counts['creatures'] = type_counts.get('creatures', 0) + 1
            if 'artifact' in type_line:
                type_counts['artifacts'] = type_counts.get('artifacts', 0) + 1
            if 'enchantment' in type_line:
                type_counts['enchantments'] = type_counts.get('enchantments', 0) + 1
            if 'instant' in type_line:
                type_counts['instants'] = type_counts.get('instants', 0) + 1
            if 'sorcery' in type_line:
                type_counts['sorceries'] = type_counts.get('sorceries', 0) + 1
            if 'planeswalker' in type_line:
                type_counts['planeswalkers'] = type_counts.get('planeswalkers', 0) + 1
            if 'legendary' in type_line:
                legendary_count += 1
        
        balance_report['type_distribution'] = type_counts
        
        # Check balance requirements
        requirements = commander_analysis.get('balance_requirements', {})
        
        if 'legendary_spells_min' in requirements:
            min_legendary = requirements['legendary_spells_min']
            if legendary_count < min_legendary:
                balance_report['meets_requirements'] = False
                balance_report['issues'].append(f"Only {legendary_count} legendary spells, need {min_legendary}")
                balance_report['recommendations'].append("Add more legendary spells to trigger commander ability")
        
        return balance_report
