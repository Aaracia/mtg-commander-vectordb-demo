"""Commander Search Agent - Data schemas and validation"""

from dataclasses import dataclass
from typing import Dict, Any, List, Optional
from utils.types import Message


@dataclass
class CommanderSearchRequest:
    """Request schema for commander search"""
    colors: str
    strategy: str
    budget: Optional[int] = None
    power_level: Optional[int] = None
    commander_name: Optional[str] = None
    exclude_commanders: Optional[List[str]] = None
    
    @classmethod
    def from_message(cls, message: Message) -> 'CommanderSearchRequest':
        """Create request from message"""
        data = message.data if hasattr(message, 'data') else message
        return cls(
            colors=data.get('colors', ''),
            strategy=data.get('strategy', ''),
            budget=data.get('budget'),
            power_level=data.get('power_level'),
            commander_name=data.get('commander'),
            exclude_commanders=data.get('exclude_commanders', [])
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'colors': self.colors,
            'strategy': self.strategy,
            'budget': self.budget,
            'power_level': self.power_level,
            'commander_name': self.commander_name,
            'exclude_commanders': self.exclude_commanders
        }


@dataclass
class CommanderCandidate:
    """Individual commander candidate"""
    name: str
    mana_cost: str
    color_identity: str
    type_line: str
    oracle_text: str
    power: Optional[int]
    toughness: Optional[int]
    cmc: int
    price_usd: Optional[float]
    edhrec_rank: Optional[int]
    suitability_score: float
    power_level_estimate: int
    explanation: str
    synergy_tags: List[str]
    
    @classmethod
    def from_db_row(cls, row: Dict[str, Any]) -> 'CommanderCandidate':
        """Create from database row"""
        return cls(
            name=row.get('name', ''),
            mana_cost=row.get('mana_cost', ''),
            color_identity=row.get('color_identity', ''),
            type_line=row.get('type_line', ''),
            oracle_text=row.get('oracle_text', ''),
            power=row.get('power'),
            toughness=row.get('toughness'),
            cmc=row.get('cmc', 0),
            price_usd=row.get('price_usd'),
            edhrec_rank=row.get('edhrec_rank'),
            suitability_score=row.get('suitability_score', 0.0),
            power_level_estimate=row.get('power_level_estimate', 5),
            explanation=row.get('explanation', ''),
            synergy_tags=row.get('synergy_tags', [])
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'name': self.name,
            'mana_cost': self.mana_cost,
            'color_identity': self.color_identity,
            'type_line': self.type_line,
            'oracle_text': self.oracle_text,
            'power': self.power,
            'toughness': self.toughness,
            'cmc': self.cmc,
            'price_usd': self.price_usd,
            'edhrec_rank': self.edhrec_rank,
            'suitability_score': self.suitability_score,
            'power_level_estimate': self.power_level_estimate,
            'explanation': self.explanation,
            'synergy_tags': self.synergy_tags
        }


@dataclass
class CommanderSearchResult:
    """Result schema for commander search"""
    commanders: List[CommanderCandidate]
    search_criteria: CommanderSearchRequest
    total_found: int
    search_time_ms: Optional[float] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'commanders': [cmd.to_dict() for cmd in self.commanders],
            'search_criteria': self.search_criteria.to_dict(),
            'total_found': self.total_found,
            'search_time_ms': self.search_time_ms
        }
    
    def get_top_commander(self) -> Optional[CommanderCandidate]:
        """Get the highest-ranked commander"""
        return self.commanders[0] if self.commanders else None
    
    def filter_by_budget(self, max_budget: float) -> 'CommanderSearchResult':
        """Filter commanders by budget"""
        filtered = [
            cmd for cmd in self.commanders 
            if cmd.price_usd is None or cmd.price_usd <= max_budget
        ]
        return CommanderSearchResult(
            commanders=filtered,
            search_criteria=self.search_criteria,
            total_found=len(filtered),
            search_time_ms=self.search_time_ms
        )
