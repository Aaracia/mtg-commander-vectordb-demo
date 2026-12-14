"""Core Types - Base classes and data structures for the multi-agent system"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, Union
from datetime import datetime


@dataclass
class Message:
    """Message passed between agents and orchestrator"""
    data: Dict[str, Any]
    timestamp: datetime = field(default_factory=datetime.now)
    source: Optional[str] = None
    message_type: str = "data"
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get value from message data"""
        return self.data.get(key, default)
    
    def update(self, updates: Dict[str, Any]):
        """Update message data"""
        self.data.update(updates)


@dataclass
class State:
    """Workflow state that accumulates data from agents"""
    data: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get value from state"""
        return self.data.get(key, default)
    
    def update(self, updates: Dict[str, Any]):
        """Update state data"""
        self.data.update(updates)
        self.updated_at = datetime.now()
    
    def set(self, key: str, value: Any):
        """Set a specific key-value pair"""
        self.data[key] = value
        self.updated_at = datetime.now()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert state to dictionary"""
        return {
            'data': self.data,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }


@dataclass
class Result:
    """Result returned by agents"""
    success: bool
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    execution_time: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def success(cls, data: Dict[str, Any], execution_time: Optional[float] = None) -> 'Result':
        """Create a successful result"""
        return cls(
            success=True,
            data=data,
            execution_time=execution_time
        )
    
    @classmethod
    def error(cls, error_message: str, data: Optional[Dict[str, Any]] = None) -> 'Result':
        """Create an error result"""
        return cls(
            success=False,
            data=data or {},
            error=error_message
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary"""
        return {
            'success': self.success,
            'data': self.data,
            'error': self.error,
            'execution_time': self.execution_time,
            'metadata': self.metadata
        }


class Agent(ABC):
    """Base class for all agents in the system"""
    
    def __init__(self, config: Dict[str, Any], db_client, llm_client, logger):
        self.config = config
        self.db_client = db_client
        self.llm_client = llm_client
        self.logger = logger
        
        # Agent metadata
        self.agent_name = self.__class__.__name__
        self.version = "1.0.0"
        self.capabilities = []
        
    @abstractmethod
    async def run(self, input_msg: Message, context: State) -> Result:
        """Main execution method for the agent"""
        pass
    
    async def validate_input(self, input_msg: Message) -> bool:
        """Validate input message format"""
        return True
    
    async def cleanup(self):
        """Cleanup resources if needed"""
        pass
    
    def get_config(self, key: str, default: Any = None) -> Any:
        """Get configuration value"""
        return self.config.get(key, default)
    
    def get_metadata(self) -> Dict[str, Any]:
        """Get agent metadata"""
        return {
            'name': self.agent_name,
            'version': self.version,
            'capabilities': self.capabilities,
            'config_keys': list(self.config.keys())
        }


@dataclass
class Card:
    """MTG Card data structure"""
    id: str
    name: str
    mana_cost: Optional[str] = None
    cmc: int = 0
    color_identity: str = ""
    type_line: Optional[str] = None
    oracle_text: Optional[str] = None
    power: Optional[int] = None
    toughness: Optional[int] = None
    legalities: Dict[str, str] = field(default_factory=dict)
    price_usd: Optional[float] = None
    edhrec_rank: Optional[int] = None
    set_code: Optional[str] = None
    rarity: Optional[str] = None
    
    def is_legal_in_format(self, format_name: str) -> bool:
        """Check if card is legal in a format"""
        return self.legalities.get(format_name, 'not_legal') == 'legal'
    
    def is_commander_legal(self) -> bool:
        """Check if card is legal in Commander"""
        return self.is_legal_in_format('commander')
    
    def is_legendary_creature(self) -> bool:
        """Check if card is a legendary creature (potential commander)"""
        return (self.type_line and 
                'legendary' in self.type_line.lower() and 
                'creature' in self.type_line.lower())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'id': self.id,
            'name': self.name,
            'mana_cost': self.mana_cost,
            'cmc': self.cmc,
            'color_identity': self.color_identity,
            'type_line': self.type_line,
            'oracle_text': self.oracle_text,
            'power': self.power,
            'toughness': self.toughness,
            'legalities': self.legalities,
            'price_usd': self.price_usd,
            'edhrec_rank': self.edhrec_rank,
            'set_code': self.set_code,
            'rarity': self.rarity
        }


@dataclass
class Deck:
    """MTG Deck data structure"""
    commander: Optional[Card] = None
    main_deck: list[Card] = field(default_factory=list)
    sideboard: list[Card] = field(default_factory=list)
    name: Optional[str] = None
    description: Optional[str] = None
    strategy: Optional[str] = None
    colors: Optional[str] = None
    estimated_price: float = 0.0
    power_level: int = 5
    
    def get_total_cards(self) -> int:
        """Get total number of cards in deck"""
        return len(self.main_deck) + (1 if self.commander else 0)
    
    def get_color_identity(self) -> str:
        """Get deck's color identity"""
        if self.commander:
            return self.commander.color_identity
        return self.colors or ""
    
    def calculate_estimated_price(self) -> float:
        """Calculate estimated deck price"""
        total = 0.0
        
        if self.commander and self.commander.price_usd:
            total += self.commander.price_usd
        
        for card in self.main_deck:
            if card.price_usd:
                total += card.price_usd
        
        self.estimated_price = total
        return total
    
    def get_mana_curve(self) -> Dict[int, int]:
        """Get mana curve distribution"""
        curve = {}
        
        for card in self.main_deck:
            cmc = card.cmc
            curve[cmc] = curve.get(cmc, 0) + 1
        
        return curve
    
    def get_type_distribution(self) -> Dict[str, int]:
        """Get card type distribution"""
        types = {}
        
        for card in self.main_deck:
            if card.type_line:
                # Extract primary type
                primary_type = card.type_line.split('—')[0].strip().split()[-1]
                types[primary_type] = types.get(primary_type, 0) + 1
        
        return types
    
    def validate_commander_legality(self) -> Dict[str, Any]:
        """Validate deck for Commander format"""
        issues = []
        
        # Check commander
        if not self.commander:
            issues.append("No commander specified")
        elif not self.commander.is_legendary_creature():
            issues.append("Commander must be a legendary creature")
        elif not self.commander.is_commander_legal():
            issues.append("Commander is not legal in Commander format")
        
        # Check singleton rule
        card_counts = {}
        for card in self.main_deck:
            if not card.name.lower().startswith('basic '):
                card_counts[card.name] = card_counts.get(card.name, 0) + 1
        
        duplicates = {name: count for name, count in card_counts.items() if count > 1}
        if duplicates:
            issues.append(f"Singleton violations: {duplicates}")
        
        # Check color identity
        commander_colors = set(self.commander.color_identity) if self.commander else set()
        for card in self.main_deck:
            card_colors = set(card.color_identity)
            if not card_colors.issubset(commander_colors):
                issues.append(f"Color identity violation: {card.name}")
        
        # Check deck size
        total_cards = self.get_total_cards()
        if total_cards != 100:
            issues.append(f"Deck must have exactly 100 cards, has {total_cards}")
        
        return {
            'legal': len(issues) == 0,
            'issues': issues
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'commander': self.commander.to_dict() if self.commander else None,
            'main_deck': [card.to_dict() for card in self.main_deck],
            'sideboard': [card.to_dict() for card in self.sideboard],
            'name': self.name,
            'description': self.description,
            'strategy': self.strategy,
            'colors': self.colors,
            'estimated_price': self.estimated_price,
            'power_level': self.power_level,
            'total_cards': self.get_total_cards(),
            'mana_curve': self.get_mana_curve(),
            'type_distribution': self.get_type_distribution()
        }
