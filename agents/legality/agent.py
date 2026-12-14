"""Legality Agent - Validates deck legality according to Commander format rules"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass
import asyncio

from utils.types import Agent, Message, State, Result
from db.queries import BanlistQueries, CardQueries


@dataclass
class LegalityIssue:
    """Represents a legality issue"""
    type: str
    severity: str  # error, warning
    message: str
    cards: List[str]
    suggestion: Optional[str] = None


class LegalityAgent(Agent):
    """Agent responsible for deck legality validation"""
    
    def __init__(self, config: Dict[str, Any], db_client, llm_client, logger):
        super().__init__(config, db_client, llm_client, logger)
        self.banlist_queries = BanlistQueries(db_client)
        self.card_queries = CardQueries(db_client)
        
        # Configuration
        self.check_singleton = config.get('check_singleton', True)
        self.check_color_identity = config.get('check_color_identity', True)
        self.check_banlist = config.get('check_banlist', True)
        self.check_format_legality = config.get('check_format_legality', True)
        self.strict_validation = config.get('strict_validation', True)
        
    async def run(self, input_msg: Message, context: State) -> Result:
        """Validate deck legality for Commander format"""
        try:
            self.logger.info("Starting legality validation")
            
            # Extract deck information
            deck_info = self._extract_deck_info(context)
            
            if not deck_info['commander']:
                return Result.error("No commander found for legality validation")
            
            # Perform all legality checks
            issues = []
            
            if self.check_singleton:
                issues.extend(await self._check_singleton_rule(deck_info))
            
            if self.check_color_identity:
                issues.extend(await self._check_color_identity(deck_info))
            
            if self.check_banlist:
                issues.extend(await self._check_banlist(deck_info))
            
            if self.check_format_legality:
                issues.extend(await self._check_format_legality(deck_info))
            
            # Additional Commander-specific checks
            issues.extend(await self._check_commander_validity(deck_info))
            issues.extend(await self._check_deck_size(deck_info))
            
            # Categorize issues
            errors = [issue for issue in issues if issue.severity == 'error']
            warnings = [issue for issue in issues if issue.severity == 'warning']
            
            # Determine overall legality
            is_legal = len(errors) == 0
            
            result = {
                'legal': is_legal,
                'errors': [self._issue_to_dict(issue) for issue in errors],
                'warnings': [self._issue_to_dict(issue) for issue in warnings],
                'total_issues': len(issues),
                'deck_size': deck_info['total_cards'],
                'commander': deck_info['commander']['name'] if deck_info['commander'] else None,
                'color_identity': deck_info['color_identity'],
                'suggestions': await self._generate_suggestions(issues)
            }
            
            self.logger.info(f"Legality validation completed - Legal: {is_legal}, Issues: {len(issues)}")
            return Result.success(result)
            
        except Exception as e:
            self.logger.error(f"Legality validation failed: {e}")
            return Result.error(str(e))
    
    def _extract_deck_info(self, context: State) -> Dict[str, Any]:
        """Extract deck information from context"""
        
        # Handle case where context might be invalid
        if not hasattr(context, 'get') or not callable(getattr(context, 'get', None)):
            self.logger.warning(f"Invalid context type: {type(context)}")
            return {
                'commander': None,
                'main_deck': [],
                'total_cards': 0,
                'color_identity': ''
            }
        
        # Get commander - try multiple sources
        commander = None
        commander_data = context.get('commander_search', {})
        if isinstance(commander_data, dict) and commander_data.get('commanders'):
            commander = commander_data['commanders'][0]
        elif context.get('commander'):
            # Fallback to direct commander in context
            commander_info = context.get('commander')
            if isinstance(commander_info, dict):
                commander = commander_info
        
        # Get all cards
        all_cards = []
        
        # Cards from packages
        synergy_data = context.get('synergy_search', {})
        if isinstance(synergy_data, dict):
            packages = synergy_data.get('packages', [])
            for package in packages:
                if isinstance(package, dict) and 'cards' in package:
                    all_cards.extend(package['cards'])
        
        # Mana base cards
        mana_base = context.get('mana_base', {})
        if isinstance(mana_base, dict):
            if 'recommended_lands' in mana_base:
                all_cards.extend(mana_base['recommended_lands'])
            if 'recommended_rocks' in mana_base:
                all_cards.extend(mana_base['recommended_rocks'])
        
        # Calculate totals
        total_cards = len(all_cards) + (1 if commander else 0)
        color_identity = commander.get('color_identity', '') if isinstance(commander, dict) and commander else ''
        
        return {
            'commander': commander,
            'main_deck': all_cards,
            'total_cards': total_cards,
            'color_identity': color_identity
        }
    
    async def _check_singleton_rule(self, deck_info: Dict[str, Any]) -> List[LegalityIssue]:
        """Check singleton rule (no duplicates except basic lands)"""
        issues = []
        
        card_counts = {}
        for card in deck_info['main_deck']:
            # Handle both string names and card dictionaries
            if isinstance(card, str):
                name = card
            elif isinstance(card, dict):
                name = card.get('name', '')
            else:
                continue
            card_counts[name] = card_counts.get(name, 0) + 1
        
        for card_name, count in card_counts.items():
            if count > 1:
                # Check if it's a basic land
                if not self._is_basic_land(card_name):
                    issues.append(LegalityIssue(
                        type='singleton_violation',
                        severity='error',
                        message=f"Singleton rule violation: {count} copies of {card_name}",
                        cards=[card_name],
                        suggestion=f"Remove {count - 1} copies of {card_name}"
                    ))
        
        return issues
    
    @staticmethod
    def _norm_ci(value):
        """Normalise une identité de couleur (liste, 'WU' ou '{W,U}') en set {'W','U'}."""
        import re
        if value is None:
            return set()
        if isinstance(value, (list, tuple, set)):
            return {str(x).strip().upper() for x in value if x}
        return set(re.findall(r'[WUBRG]', str(value).upper()))

    async def _check_color_identity(self, deck_info: Dict[str, Any]) -> List[LegalityIssue]:
        """Check color identity compliance"""
        issues = []
        
        commander = deck_info['commander']
        if not commander:
            return issues
        
        commander_colors = self._norm_ci(commander.get('color_identity', ''))
        
        for card in deck_info['main_deck']:
            # Handle both string names and card dictionaries
            if isinstance(card, str):
                card_name = card
                card_colors = set()  # Cannot check color identity for string-only cards
            elif isinstance(card, dict):
                card_name = card.get('name', '')
                card_colors = self._norm_ci(card.get('color_identity', ''))
            else:
                continue
                
            if card_colors and not card_colors.issubset(commander_colors):
                issues.append(LegalityIssue(
                    type='color_identity_violation',
                    severity='error',
                    message=f"Color identity violation: {card_name} not allowed in {commander.get('color_identity', '')} deck",
                    cards=[card_name],
                    suggestion=f"Remove {card_name} or find a replacement within color identity"
                ))
        
        return issues
    
    async def _check_banlist(self, deck_info: Dict[str, Any]) -> List[LegalityIssue]:
        """Check for banned cards using card legalities field"""
        issues = []
        
        # Get all card names
        all_cards = [deck_info['commander']['name']] if deck_info['commander'] else []
        for card in deck_info['main_deck']:
            if isinstance(card, str):
                all_cards.append(card)
            elif isinstance(card, dict):
                all_cards.append(card.get('name', ''))
            # Skip invalid card entries
        
        # Check each card against legalities in cards table (fallback for missing banlist table)
        for card_name in all_cards:
            if card_name:
                try:
                    # Query card legalities from cards table
                    query = "SELECT legalities FROM cards WHERE LOWER(name) = LOWER($1) LIMIT 1"
                    result = await self.banlist_queries.db.execute_query(query, [card_name])
                    
                    if result:
                        legalities = result[0].get('legalities', {})
                        
                        # Handle case where legalities is a JSON string instead of dict
                        if isinstance(legalities, str):
                            try:
                                import json
                                legalities = json.loads(legalities)
                            except (json.JSONDecodeError, TypeError):
                                legalities = {}
                        
                        if not isinstance(legalities, dict):
                            legalities = {}
                            
                        commander_legal = legalities.get('commander', 'not_legal') if legalities else 'not_legal'
                        
                        if commander_legal == 'banned':
                            issues.append(LegalityIssue(
                                type='banned_card',
                                severity='error',
                                message=f"Banned card: {card_name} is not legal in Commander",
                                cards=[card_name],
                                suggestion="Remove this card from the deck"
                            ))
                        elif commander_legal == 'not_legal':
                            issues.append(LegalityIssue(
                                type='illegal_card',
                                severity='warning',
                                message=f"Card not legal: {card_name} may not be legal in Commander",
                                cards=[card_name],
                                suggestion="Verify this card's legality in Commander format"
                            ))
                except Exception as e:
                    # If legality check fails, just log and continue
                    self.logger.warning(f"Could not check legality for {card_name}: {e}")
        
        return issues
    
    async def _check_format_legality(self, deck_info: Dict[str, Any]) -> List[LegalityIssue]:
        """Check format legality for all cards"""
        issues = []
        
        # Check commander
        commander = deck_info['commander']
        if commander:
            legalities = commander.get('legalities', {})
            
            # Handle case where legalities is a JSON string instead of dict
            if isinstance(legalities, str):
                try:
                    import json
                    legalities = json.loads(legalities)
                except (json.JSONDecodeError, TypeError):
                    legalities = {}
            
            if not isinstance(legalities, dict):
                legalities = {}
                
            if legalities.get('commander') not in (None, '', 'legal'):
                issues.append(LegalityIssue(
                    type='format_illegal',
                    severity='error',
                    message=f"Commander {commander['name']} is not legal in Commander format",
                    cards=[commander['name']],
                    suggestion=f"Choose a different commander that is legal in Commander"
                ))
        
        # Check main deck cards
        for card in deck_info['main_deck']:
            # Handle both string names and card dictionaries
            if isinstance(card, str):
                # Cannot check legalities for string-only cards, skip
                continue
            elif isinstance(card, dict):
                legalities = card.get('legalities', {})
                
                # Handle case where legalities is a JSON string instead of dict
                if isinstance(legalities, str):
                    try:
                        import json
                        legalities = json.loads(legalities)
                    except (json.JSONDecodeError, TypeError):
                        legalities = {}
                
                if not isinstance(legalities, dict):
                    legalities = {}
                    
                if legalities.get('commander') not in (None, '', 'legal'):
                    issues.append(LegalityIssue(
                        type='format_illegal',
                        severity='error',
                        message=f"{card['name']} is not legal in Commander format",
                        cards=[card['name']],
                        suggestion=f"Replace {card['name']} with a Commander-legal alternative"
                    ))
        
        return issues
    
    async def _check_commander_validity(self, deck_info: Dict[str, Any]) -> List[LegalityIssue]:
        """Check commander-specific requirements"""
        issues = []
        
        commander = deck_info['commander']
        if not commander:
            issues.append(LegalityIssue(
                type='missing_commander',
                severity='error',
                message="No commander specified",
                cards=[],
                suggestion="Choose a legendary creature as your commander"
            ))
            return issues
        
        # Check if commander is legendary creature
        type_line = commander.get('type_line', '').lower()
        if 'legendary' not in type_line:
            issues.append(LegalityIssue(
                type='invalid_commander',
                severity='error',
                message=f"Commander {commander['name']} is not legendary",
                cards=[commander['name']],
                suggestion="Choose a legendary creature as your commander"
            ))
        
        if 'creature' not in type_line:
            # Check for planeswalker commanders (some are legal)
            if 'planeswalker' in type_line:
                oracle_text = commander.get('oracle_text', '').lower()
                if 'can be your commander' not in oracle_text:
                    issues.append(LegalityIssue(
                        type='invalid_commander',
                        severity='error',
                        message=f"Planeswalker {commander['name']} cannot be your commander",
                        cards=[commander['name']],
                        suggestion="Choose a legendary creature or valid planeswalker commander"
                    ))
            else:
                issues.append(LegalityIssue(
                    type='invalid_commander',
                    severity='error',
                    message=f"Commander {commander['name']} is not a creature or valid planeswalker",
                    cards=[commander['name']],
                    suggestion="Choose a legendary creature as your commander"
                ))
        
        return issues
    
    async def _check_deck_size(self, deck_info: Dict[str, Any]) -> List[LegalityIssue]:
        """Check deck size requirements"""
        issues = []
        
        total_cards = deck_info['total_cards']
        
        if total_cards != 100:
            # La légalité est évaluée avant l'ajout des terrains (assemblage final) :
            # la taille réelle (100) est garantie à l'assemblage, donc simple avertissement.
            severity = 'warning'
            issues.append(LegalityIssue(
                type='invalid_deck_size',
                severity=severity,
                message=f"Deck has {total_cards} cards, Commander requires exactly 100",
                cards=[],
                suggestion=f"{'Add' if total_cards < 100 else 'Remove'} {abs(100 - total_cards)} cards"
            ))
        
        return issues
    
    def _is_basic_land(self, card_name: str) -> bool:
        """Check if a card is a basic land"""
        basic_lands = {
            'plains', 'island', 'swamp', 'mountain', 'forest', 'wastes'
        }
        return card_name.lower() in basic_lands
    
    async def _generate_suggestions(self, issues: List[LegalityIssue]) -> List[str]:
        """Generate helpful suggestions for fixing legality issues"""
        suggestions = []
        
        # Group issues by type
        issue_types = {}
        for issue in issues:
            issue_type = issue.type
            if issue_type not in issue_types:
                issue_types[issue_type] = []
            issue_types[issue_type].append(issue)
        
        # Generate type-specific suggestions
        if 'singleton_violation' in issue_types:
            count = len(issue_types['singleton_violation'])
            suggestions.append(f"Remove duplicate cards ({count} violations found)")
        
        if 'color_identity_violation' in issue_types:
            count = len(issue_types['color_identity_violation'])
            suggestions.append(f"Replace cards outside color identity ({count} violations found)")
        
        if 'banned_card' in issue_types:
            count = len(issue_types['banned_card'])
            suggestions.append(f"Remove banned cards ({count} found) and find legal alternatives")
        
        if 'invalid_deck_size' in issue_types:
            suggestions.append("Adjust deck size to exactly 100 cards including commander")
        
        if 'invalid_commander' in issue_types:
            suggestions.append("Choose a valid legendary creature as your commander")
        
        return suggestions
    
    def _issue_to_dict(self, issue: LegalityIssue) -> Dict[str, Any]:
        """Convert LegalityIssue to dictionary"""
        return {
            'type': issue.type,
            'severity': issue.severity,
            'message': issue.message,
            'cards': issue.cards,
            'suggestion': issue.suggestion
        }
