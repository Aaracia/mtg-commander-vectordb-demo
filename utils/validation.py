"""Validation Module - Input validation and data schemas"""

from dataclasses import dataclass
from typing import Dict, Any, List, Optional, Union
import re


@dataclass
class DeckRequest:
    """Request schema for deck generation"""
    colors: str
    strategy: str
    budget: Optional[int] = None
    language: str = "en"
    commander: Optional[str] = None
    power_level: int = 7
    output_prefix: Optional[str] = None
    exclude_cards: List[str] = None
    include_cards: List[str] = None
    
    def __post_init__(self):
        """Validate and normalize data after initialization"""
        self.colors = self.colors.upper()
        self.strategy = self.strategy.lower()
        self.language = self.language.lower()
        
        if self.exclude_cards is None:
            self.exclude_cards = []
        if self.include_cards is None:
            self.include_cards = []
        
        # Validate inputs
        if not validate_color_identity(self.colors):
            raise ValueError(f"Invalid color identity: {self.colors}")
        
        if self.strategy not in VALID_STRATEGIES:
            raise ValueError(f"Invalid strategy: {self.strategy}. Must be one of: {VALID_STRATEGIES}")
        
        if self.language not in VALID_LANGUAGES:
            raise ValueError(f"Invalid language: {self.language}. Must be one of: {VALID_LANGUAGES}")
        
        if not (1 <= self.power_level <= 10):
            raise ValueError(f"Power level must be between 1 and 10, got: {self.power_level}")
        
        if self.budget is not None and self.budget < 0:
            raise ValueError(f"Budget must be non-negative, got: {self.budget}")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'colors': self.colors,
            'strategy': self.strategy,
            'budget': self.budget,
            'language': self.language,
            'commander': self.commander,
            'power_level': self.power_level,
            'output_prefix': self.output_prefix,
            'exclude_cards': self.exclude_cards,
            'include_cards': self.include_cards
        }


# Valid MTG color combinations
VALID_COLORS = {'W', 'U', 'B', 'R', 'G'}

# Valid strategies - Comprehensive Commander archetypes
VALID_STRATEGIES = {
    # Core archetypes
    'aggro', 'control', 'combo', 'midrange', 'voltron', 'tokens', 
    'ramp', 'tribal', 'stax', 'group_hug', 'aristocrats', 'spellslinger',
    'reanimator', 'artifacts', 'enchantments', 'lands', 'superfriends',
    
    # Chaos & Random effects
    'chaos', 'random', 'coin_flip', 'dice_roll', 'wacky',
    
    # Mill & Library manipulation
    'mill', 'self_mill', 'library_manipulation', 'dredge',
    
    # Damage & Life strategies
    'burn', 'lifegain', 'lifeloss', 'damage_redirection', 'pain',
    
    # Graveyard strategies
    'graveyard', 'flashback', 'threshold', 'delve', 'escape',
    
    # Storm & Spell chains
    'storm', 'spell_velocity', 'cantrips', 'ritual',
    
    # Creature-based control
    'hatebears', 'death_and_taxes', 'prison', 'lockdown',
    
    # Defensive strategies
    'pillowfort', 'fog', 'prevent_damage', 'redirect',
    
    # Big mana strategies
    'big_mana', 'ramp_into_fatties', 'eldrazi', 'x_spells',
    
    # Mechanic-based
    'cascade', 'madness', 'cycling', 'flashback', 'morph', 'manifest',
    'suspend', 'echo', 'buyback', 'kicker', 'overload', 'miracle',
    'transform', 'meld', 'double_faced', 'adventure', 'mutate',
    'companion', 'foretell', 'disturb', 'cleave', 'channel',
    
    # Speed & Timing
    'flash', 'instant_speed', 'tempo', 'rush', 'blitz',
    
    # Transformation strategies
    'polymorph', 'clone', 'steal_effects', 'mind_control',
    
    # Resource strategies
    'card_advantage', 'hand_size', 'no_max_hand', 'discard',
    'wheel_effects', 'symmetrical_draw',
    
    # Combat strategies
    'combat_tricks', 'double_strike', 'first_strike', 'trample',
    'flying', 'unblockable', 'menace', 'intimidate',
    
    # Alternative win conditions
    'alternate_wincons', 'laboratory_maniac', 'door_to_nothingness',
    'approach_of_the_second_sun', 'test_of_endurance',
    
    # Multiplayer specific
    'politics', 'kingmaker', 'archenemy', 'two_headed_giant',
    'conspiracy', 'monarch', 'initiative',
    
    # Resource denial
    'land_destruction', 'mana_denial', 'resource_denial', 'winter_orb',
    
    # Synergy-based
    'energy', 'experience_counters', 'charge_counters', 'loyalty',
    'proliferate', 'infect', 'poison', 'toxic',
    
    # Tribal variants
    'changeling', 'shapeshifter', 'universal_tribal',
    
    # Unique strategies
    'chair_tribal', 'bad_stuff', 'jank', 'meme', 'theme_deck',
    'flavor_win', 'budget', 'pauper_edh', 'peasant_edh'
}

# Valid languages
VALID_LANGUAGES = {'en', 'fr'}

# Valid power levels (1-10 scale)
VALID_POWER_LEVELS = list(range(1, 11))


def validate_color_identity(colors: str) -> bool:
    """Validate MTG color identity string"""
    if not colors:
        return True  # Colorless is valid
    
    # Check if all characters are valid colors
    for color in colors:
        if color not in VALID_COLORS:
            return False
    
    # Check for duplicates
    if len(set(colors)) != len(colors):
        return False
    
    # Check length (max 5 colors)
    if len(colors) > 5:
        return False
    
    return True


def validate_mana_cost(mana_cost: str) -> bool:
    """Validate MTG mana cost string"""
    if not mana_cost:
        return True  # Empty mana cost is valid (for lands, etc.)
    
    # Basic regex for mana cost validation
    # Matches patterns like {1}{W}{U}, {X}{R}{R}, {2/W}, etc.
    mana_pattern = r'^(\{[0-9XYZWUBRG/]+\})*$'
    
    return bool(re.match(mana_pattern, mana_cost))


def validate_card_name(name: str) -> bool:
    """Validate card name"""
    if not name or not isinstance(name, str):
        return False
    
    # Basic validation - non-empty string, reasonable length
    if len(name.strip()) == 0 or len(name) > 200:
        return False
    
    return True


def validate_deck_size(deck_size: int, format_name: str = 'commander') -> bool:
    """Validate deck size for format"""
    format_sizes = {
        'commander': 100,
        'standard': 60,
        'modern': 60,
        'legacy': 60,
        'vintage': 60,
        'pauper': 60
    }
    
    required_size = format_sizes.get(format_name, 60)
    return deck_size == required_size


def validate_singleton_rule(card_list: List[str], allow_basic_lands: bool = True) -> Dict[str, Any]:
    """Validate singleton rule (no duplicates except basic lands)"""
    card_counts = {}
    violations = []
    
    for card_name in card_list:
        card_counts[card_name] = card_counts.get(card_name, 0) + 1
    
    for card_name, count in card_counts.items():
        if count > 1:
            # Check if it's a basic land
            if allow_basic_lands and is_basic_land(card_name):
                continue
            violations.append({
                'card': card_name,
                'count': count
            })
    
    return {
        'valid': len(violations) == 0,
        'violations': violations
    }


def is_basic_land(card_name: str) -> bool:
    """Check if a card is a basic land"""
    basic_lands = {
        'plains', 'island', 'swamp', 'mountain', 'forest',
        'wastes'  # Colorless basic land
    }
    
    return card_name.lower() in basic_lands


def validate_color_identity_compliance(card_colors: List[str], commander_colors: str) -> bool:
    """Validate that all cards comply with commander's color identity"""
    commander_color_set = set(commander_colors)
    
    for card_color_identity in card_colors:
        card_color_set = set(card_color_identity)
        if not card_color_set.issubset(commander_color_set):
            return False
    
    return True


def validate_budget_constraint(card_prices: List[float], max_budget: float) -> Dict[str, Any]:
    """Validate budget constraints"""
    total_price = sum(price for price in card_prices if price is not None)
    over_budget = total_price > max_budget
    
    return {
        'valid': not over_budget,
        'total_price': total_price,
        'max_budget': max_budget,
        'over_by': max(0, total_price - max_budget)
    }


def validate_power_level_consistency(estimated_power: int, target_power: int, 
                                   tolerance: int = 1) -> bool:
    """Validate that deck power level is within tolerance of target"""
    return abs(estimated_power - target_power) <= tolerance


def sanitize_card_name(name: str) -> str:
    """Sanitize card name for database queries"""
    if not name:
        return ""
    
    # Remove extra whitespace
    name = name.strip()
    
    # Remove special characters that might cause issues
    name = re.sub(r'[^\w\s\-\',.]', '', name)
    
    return name


def normalize_strategy_name(strategy: str) -> str:
    """Normalize strategy name to standard format"""
    strategy = strategy.lower().strip()
    
    # Handle common variations
    strategy_mappings = {
        'aggression': 'aggro',
        'aggressive': 'aggro',
        'beatdown': 'aggro',
        'controlling': 'control',
        'permission': 'control',
        'combination': 'combo',
        'synergy': 'combo',
        'midrange': 'midrange',
        'value': 'midrange',
        'equipment': 'voltron',
        'aura': 'voltron',
        'token': 'tokens',
        'go-wide': 'tokens',
        'mana': 'ramp',
        'acceleration': 'ramp',
        'creature': 'tribal',
        'type': 'tribal'
    }
    
    return strategy_mappings.get(strategy, strategy)


def validate_agent_config(config: Dict[str, Any], required_keys: List[str]) -> Dict[str, Any]:
    """Validate agent configuration"""
    missing_keys = []
    invalid_values = []
    
    for key in required_keys:
        if key not in config:
            missing_keys.append(key)
        elif config[key] is None:
            invalid_values.append(f"{key} cannot be None")
    
    return {
        'valid': len(missing_keys) == 0 and len(invalid_values) == 0,
        'missing_keys': missing_keys,
        'invalid_values': invalid_values
    }


class ValidationError(Exception):
    """Custom exception for validation errors"""
    
    def __init__(self, message: str, field: str = None, value: Any = None):
        super().__init__(message)
        self.field = field
        self.value = value
        self.message = message
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API responses"""
        return {
            'error': 'validation_error',
            'message': self.message,
            'field': self.field,
            'value': self.value
        }
