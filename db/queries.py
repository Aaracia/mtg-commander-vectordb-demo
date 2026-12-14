"""Database Queries - Parameterized SQL queries for MTG data"""

from typing import Dict, Any, List, Optional, Union
import json


class BaseQueries:
    """Base class for database queries"""
    
    def __init__(self, db_client):
        self.db = db_client
    
    def _build_where_clause(self, filters: Dict[str, Any]) -> tuple[str, List]:
        """Build WHERE clause from filters dictionary"""
        conditions = []
        params = []
        param_count = 0
        
        for field, value in filters.items():
            param_count += 1
            
            if isinstance(value, dict):
                # Handle operators like {'$gte': 5, '$lte': 10}
                for op, val in value.items():
                    if op == '$gte':
                        conditions.append(f"{field} >= ${param_count}")
                    elif op == '$lte':
                        conditions.append(f"{field} <= ${param_count}")
                    elif op == '$gt':
                        conditions.append(f"{field} > ${param_count}")
                    elif op == '$lt':
                        conditions.append(f"{field} < ${param_count}")
                    elif op == '$ne':
                        conditions.append(f"{field} != ${param_count}")
                    elif op == '$in':
                        placeholders = ','.join([f"${param_count + i}" for i in range(len(val))])
                        conditions.append(f"{field} IN ({placeholders})")
                        params.extend(val)
                        param_count += len(val) - 1
                        continue
                    params.append(val)
                    param_count += 1
            elif isinstance(value, list):
                # Handle IN clause
                placeholders = ','.join([f"${param_count + i}" for i in range(len(value))])
                conditions.append(f"{field} IN ({placeholders})")
                params.extend(value)
                param_count += len(value) - 1
            elif isinstance(value, str) and '%' in value:
                # Handle LIKE clause
                conditions.append(f"{field} LIKE ${param_count}")
                params.append(value)
            else:
                # Handle equality
                conditions.append(f"{field} = ${param_count}")
                params.append(value)
        
        where_clause = " AND ".join(conditions) if conditions else "1=1"
        return where_clause, params


class CommanderQueries(BaseQueries):
    """Queries specific to commander search"""
    
    async def search_commanders(self, filters: Dict[str, Any], limit: int = 50) -> List[Dict[str, Any]]:
        """Search for commanders matching criteria"""
        
        base_query = """
            SELECT 
                id, name, mana_cost, cmc, color_identity, type_line,
                oracle_text, power, toughness, legalities, 0.0 as price_usd,
                0 as edhrec_rank, set as set_code, rarity
            FROM cards 
            WHERE type_line LIKE '%Legendary%Creature%'
        """
        
        # Add filters
        where_clause, params = self._build_where_clause(filters)
        if where_clause != "1=1":
            base_query += f" AND {where_clause}"
        
        # Add ordering and limit
        base_query += f" ORDER BY name ASC LIMIT {limit}"
        
        return await self.db.execute_query(base_query, params)
    
    async def get_commander_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a specific commander by name"""
        
        query = """
            SELECT 
                id, name, mana_cost, cmc, color_identity, type_line,
                oracle_text, power, toughness, legalities, 0.0 as price_usd,
                0 as edhrec_rank, set as set_code, rarity
            FROM cards 
            WHERE LOWER(name) = LOWER($1)
            AND type_line LIKE '%Legendary%Creature%'
        """
        
        return await self.db.fetch_one(query, [name])
    
    async def get_popular_commanders(self, colors: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Get popular commanders for specific colors"""
        
        query = """
            SELECT 
                id, name, mana_cost, cmc, color_identity, type_line,
                oracle_text, power, toughness, legalities, 0.0 as price_usd,
                edhrec_rank, set as set_code, rarity
            FROM cards 
            WHERE type_line LIKE '%Legendary%Creature%'
            AND color_identity @> $1::text[] AND color_identity <@ $1::text[]
            ORDER BY edhrec_rank ASC NULLS LAST
            LIMIT $2
        """
        
        return await self.db.execute_query(query, [colors, limit])
    
    async def search_commanders_by_strategy(self, strategy: str, colors: str, 
                                          limit: int = 10) -> List[Dict[str, Any]]:
        """Search commanders that support a specific strategy"""
        
        # Strategy-specific keywords
        strategy_keywords = {
            'aggro': ['haste', 'attack', 'combat', 'damage', 'power'],
            'control': ['draw', 'counter', 'return', 'exile', 'destroy'],
            'combo': ['search', 'tutor', 'whenever', 'enters', 'sacrifice'],
            'midrange': ['value', 'card', 'creature', 'permanent'],
            'voltron': ['equip', 'aura', 'enchant', 'target', 'attach'],
            'tokens': ['token', 'create', 'copy', 'populate'],
            'ramp': ['land', 'mana', 'search', 'basic'],
            'tribal': ['creature', 'type', 'share', 'tribal']
        }
        
        keywords = strategy_keywords.get(strategy.lower(), [])
        
        if not keywords:
            # Fallback to basic search
            return await self.search_commanders({'color_identity': colors}, limit)
        
        # Build keyword search
        keyword_conditions = " OR ".join([f"LOWER(oracle_text) LIKE LOWER('%{kw}%')" for kw in keywords])
        
        query = f"""
            SELECT 
                id, name, mana_cost, cmc, color_identity, type_line,
                oracle_text, power, toughness, legalities, price_usd,
                edhrec_rank, set_code, rarity,
                (
                    {' + '.join([f"CASE WHEN LOWER(oracle_text) LIKE LOWER('%{kw}%') THEN 1 ELSE 0 END" for kw in keywords])}
                ) as strategy_score
            FROM cards 
            WHERE type_line LIKE '%Legendary%Creature%'
            AND color_identity = $1
            AND ({keyword_conditions})
            ORDER BY strategy_score DESC, edhrec_rank ASC NULLS LAST
            LIMIT $2
        """
        
        return await self.db.execute_query(query, [colors, limit])


class CardQueries(BaseQueries):
    """Queries for general card search"""
    
    async def search_cards(self, filters: Dict[str, Any], limit: int = 100) -> List[Dict[str, Any]]:
        """Search for cards matching criteria"""
        
        base_query = """
            SELECT 
                id, name, mana_cost, cmc, color_identity, type_line,
                oracle_text, power, toughness, legalities, 0.0 as price_usd,
                0 as edhrec_rank, set as set_code, rarity
            FROM cards 
        """
        
        where_clause, params = self._build_where_clause(filters)
        base_query += f" WHERE {where_clause}"
        base_query += f" ORDER BY edhrec_rank ASC NULLS LAST LIMIT {limit}"
        
        return await self.db.execute_query(base_query, params)
    
    async def search_by_type(self, card_type: str, colors: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Search cards by type and colors"""
        
        query = """
            SELECT 
                id, name, mana_cost, cmc, color_identity, type_line,
                oracle_text, power, toughness, legalities, 0.0 as price_usd,
                0 as edhrec_rank, set as set_code, rarity
            FROM cards 
            WHERE type_line LIKE $1
            AND (color_identity = $2 OR color_identity = '' OR color_identity IS NULL)
            AND legalities->>'commander' = 'legal'
            ORDER BY edhrec_rank ASC NULLS LAST
            LIMIT $3
        """
        
        return await self.db.execute_query(query, [f'%{card_type}%', colors, limit])
    
    async def search_by_keywords(self, keywords: List[str], colors: str, 
                               limit: int = 50) -> List[Dict[str, Any]]:
        """Search cards by oracle text keywords"""
        
        keyword_conditions = " AND ".join([f"LOWER(oracle_text) LIKE LOWER('%{kw}%')" for kw in keywords])
        
        query = f"""
            SELECT 
                id, name, mana_cost, cmc, color_identity, type_line,
                oracle_text, power, toughness, legalities, 0.0 as price_usd,
                0 as edhrec_rank, set as set_code, rarity
            FROM cards 
            WHERE ({keyword_conditions})
            AND (color_identity = $1 OR color_identity = '' OR color_identity IS NULL)
            AND legalities->>'commander' = 'legal'
            ORDER BY edhrec_rank ASC NULLS LAST
            LIMIT $2
        """
        
        return await self.db.execute_query(query, [colors, limit])
    
    async def get_budget_alternatives(self, card_name: str, max_price: float, 
                                    limit: int = 10) -> List[Dict[str, Any]]:
        """Find budget alternatives to a card"""
        
        # First get the original card to understand its characteristics
        original = await self.db.fetch_one(
            "SELECT type_line, oracle_text, cmc FROM cards WHERE LOWER(name) = LOWER($1)",
            [card_name]
        )
        
        if not original:
            return []
        
        # Search for similar cards under budget
        query = """
            SELECT 
                id, name, mana_cost, cmc, color_identity, type_line,
                oracle_text, power, toughness, legalities, 0.0 as price_usd,
                0 as edhrec_rank, set as set_code, rarity
            FROM cards 
            WHERE type_line LIKE $1
            AND cmc BETWEEN $2 AND $3
            -- Price filtering disabled (no price_usd column)
            AND legalities->>'commander' = 'legal'
            AND LOWER(name) != LOWER($5)
            ORDER BY name ASC
            LIMIT $6
        """
        
        # Extract main type
        main_type = original['type_line'].split('—')[0].strip() if '—' in original['type_line'] else original['type_line']
        cmc = original['cmc']
        
        return await self.db.execute_query(query, [
            f'%{main_type}%', max(0, cmc - 1), cmc + 1, max_price, card_name, limit
        ])
    
    async def get_cards_by_cmc_range(self, min_cmc: int, max_cmc: int, 
                                   colors: str, limit: int = 100) -> List[Dict[str, Any]]:
        """Get cards within a specific CMC range"""
        
        query = """
            SELECT 
                id, name, mana_cost, cmc, color_identity, type_line,
                oracle_text, power, toughness, legalities, 0.0 as price_usd,
                0 as edhrec_rank, set as set_code, rarity
            FROM cards 
            WHERE cmc BETWEEN $1 AND $2
            AND (color_identity = $3 OR color_identity = '' OR color_identity IS NULL)
            AND legalities->>'commander' = 'legal'
            ORDER BY cmc ASC, edhrec_rank ASC NULLS LAST
            LIMIT $4
        """
        
        return await self.db.execute_query(query, [min_cmc, max_cmc, colors, limit])


class RulesQueries(BaseQueries):
    """Queries for rules and interactions"""
    
    async def search_rules(self, query_text: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Search rules by text content"""
        
        query = """
            SELECT 
                rule_number, rule_text, category, subcategory,
                examples, related_rules
            FROM rules 
            WHERE LOWER(rule_text) LIKE LOWER($1)
            ORDER BY rule_number
            LIMIT $2
        """
        
        return await self.db.execute_query(query, [f'%{query_text}%', limit])
    
    async def get_rules_by_category(self, category: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Get rules by category"""
        
        query = """
            SELECT 
                rule_number, rule_text, category, subcategory,
                examples, related_rules
            FROM rules 
            WHERE LOWER(category) = LOWER($1)
            ORDER BY rule_number
            LIMIT $2
        """
        
        return await self.db.execute_query(query, [category, limit])
    
    async def get_rule_by_number(self, rule_number: str) -> Optional[Dict[str, Any]]:
        """Get a specific rule by number"""
        
        query = """
            SELECT 
                rule_number, rule_text, category, subcategory,
                examples, related_rules
            FROM rules 
            WHERE rule_number = $1
        """
        
        return await self.db.fetch_one(query, [rule_number])
    
    async def search_interaction_rules(self, keywords: List[str], 
                                     limit: int = 10) -> List[Dict[str, Any]]:
        """Search for rules related to card interactions"""
        
        keyword_conditions = " OR ".join([f"LOWER(rule_text) LIKE LOWER('%{kw}%')" for kw in keywords])
        
        query = f"""
            SELECT 
                rule_number, rule_text, category, subcategory,
                examples, related_rules
            FROM rules 
            WHERE ({keyword_conditions})
            ORDER BY 
                CASE 
                    WHEN category = 'interactions' THEN 1
                    WHEN category = 'timing' THEN 2
                    ELSE 3
                END,
                rule_number
            LIMIT $1
        """
        
        return await self.db.execute_query(query, [limit])


class BanlistQueries(BaseQueries):
    """Queries for format legality and banlists"""
    
    async def check_card_legality(self, card_name: str, format_name: str = 'commander') -> bool:
        """Check if a card is legal in a format"""
        
        # Check banlist
        banned = await self.db.fetch_one(
            "SELECT card_name FROM banlist WHERE LOWER(card_name) = LOWER($1) AND format = $2",
            [card_name, format_name]
        )
        
        if banned:
            return False
        
        # Check card legalities
        card = await self.db.fetch_one(
            "SELECT legalities FROM cards WHERE LOWER(name) = LOWER($1)",
            [card_name]
        )
        
        if not card or not card['legalities']:
            return False
    
        legalities = card['legalities']
        # Handle case where legalities is a JSON string instead of dict
        if isinstance(legalities, str):
            try:
                legalities = json.loads(legalities)
            except (json.JSONDecodeError, TypeError):
                return False
    
        if not isinstance(legalities, dict):
            return False
        
        return legalities.get(format_name, 'not_legal') == 'legal'
    
    async def get_banned_cards(self, format_name: str = 'commander') -> List[Dict[str, Any]]:
        """Get all banned cards for a format"""
        
        query = """
            SELECT card_name, banned_date, reason
            FROM banlist 
            WHERE format = $1
            ORDER BY banned_date DESC, card_name
        """
        
        return await self.db.execute_query(query, [format_name])
    
    async def validate_deck_legality(self, card_names: List[str], 
                                   format_name: str = 'commander') -> Dict[str, Any]:
        """Validate an entire deck's legality"""
        
        results = {
            'legal': True,
            'illegal_cards': [],
            'banned_cards': [],
            'singleton_violations': [],
            'total_cards': len(card_names)
        }
        
        # Check for duplicates (singleton rule)
        card_counts = {}
        for card_name in card_names:
            card_counts[card_name] = card_counts.get(card_name, 0) + 1
        
        for card_name, count in card_counts.items():
            if count > 1 and not card_name.lower().startswith('basic '):
                results['singleton_violations'].append({
                    'card': card_name,
                    'count': count
                })
                results['legal'] = False
        
        # Check individual card legality
        for card_name in set(card_names):
            is_legal = await self.check_card_legality(card_name, format_name)
            if not is_legal:
                # Check if it's banned vs just not legal
                banned = await self.db.fetch_one(
                    "SELECT card_name FROM banlist WHERE LOWER(card_name) = LOWER($1) AND format = $2",
                    [card_name, format_name]
                )
                
                if banned:
                    results['banned_cards'].append(card_name)
                else:
                    results['illegal_cards'].append(card_name)
                
                results['legal'] = False
        
        return results
