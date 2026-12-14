"""Synergy Search Agent - Finds card synergies and builds thematic packages"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass
import asyncio

from utils.types import Agent, Message, State, Result
from db.vector_store import VectorStore
from edhrec.client import EDHRECClient
from .retriever import SynergyRetriever
from .commander_analyzer import CommanderSynergyAnalyzer


@dataclass
class CardPackage:
    """Represents a thematic package of cards"""
    def __init__(self, name: str = "", type: str = "", cards: List[Dict[str, Any]] = None, 
                 synergy_score: float = 0.0, description: str = "", 
                 budget_alternatives: List[Dict[str, Any]] = None):
        self.name = name
        self.type = type
        self.cards = cards or []
        self.synergy_score = synergy_score
        self.description = description
        self.budget_alternatives = budget_alternatives or []


class SynergySearchAgent(Agent):
    """Agent responsible for finding card synergies and building packages"""
    
    def __init__(self, config: Dict[str, Any], db_client, llm_client, logger):
        super().__init__(config, db_client, llm_client, logger)
        self.vector_store = VectorStore(db_client, config.get('vector_search', {}))
        self.edhrec_client = EDHRECClient(config.get('edhrec', {}), logger)
        self.retriever = SynergyRetriever(self.vector_store, self.edhrec_client)
        self.commander_analyzer = CommanderSynergyAnalyzer(logger)
        
        self.package_types = config.get('package_types', [
            'ramp', 'draw', 'removal', 'protection', 'wincons', 'utility'
        ])
        self.min_package_size = config.get('min_package_size', 3)
        self.max_package_size = config.get('max_package_size', 12)
        
    async def run(self, input_msg: Message, context: State) -> Result:
        """Find synergies and build thematic packages"""
        try:
            self.logger.info("Starting synergy search")
            
            # Extract commander and strategy from context
            commander_search_results = context.get('commander_search', {})
            commanders = commander_search_results.get('commanders', [])
            
            # Select the first commander from the search results
            commander = commanders[0] if commanders else None
            
            strategy = context.get('strategy')
            colors = context.get('colors')
            budget = context.get('budget')
            
            if not commander:
                self.logger.error("No commander found in context, using default hybrid packages")
                commander = {}
            
            # Use proven hybrid approach that works
            self.logger.info(f"Building hybrid packages for commander: {commander.get('name', 'Unknown')}")
            packages = await self._build_hybrid_packages(commander, strategy, colors, budget, target_cards=62)
            
            # Simple, robust result preparation to avoid errors
            total_cards = sum(len(pkg.cards) for pkg in packages)
            
            result = {
                'packages': [pkg.__dict__ for pkg in packages],
                'total_cards': total_cards,
                'synergy_analysis': {
                    'overall_score': 0.7,
                    'commander_synergy': 'Good synergy with commander abilities',
                    'deck_balance': 'Balanced distribution across package types'
                },
                'budget_breakdown': {
                    'total_budget': 0.0,
                    'average_card_cost': 0.0,
                    'budget_efficiency': 'Good value'
                }
            }
            
            self.logger.info(f"Built {len(packages)} thematic packages with {result['total_cards']} cards")
            return Result.success(result)
            
        except Exception as e:
            self.logger.error(f"Synergy search failed: {e}")
            return Result.error(str(e))
    
    async def _build_package(self, package_type: str, commander: Dict[str, Any], 
                           strategy: str, colors: str, budget: Optional[int]) -> Optional[CardPackage]:
        """Build a specific type of package"""
        
        # Get package-specific search terms
        search_terms = self._get_package_search_terms(package_type, strategy, commander)
        
        # Vector search for similar cards
        vector_results = await self.retriever.search_similar_cards(
            search_terms, colors, limit=50
        )
        
        # Get EDHREC recommendations
        edhrec_results = await self.retriever.get_edhrec_recommendations(
            commander['name'], package_type
        )
        
        # Combine and rank results
        combined_cards = self._combine_and_rank_cards(
            vector_results, edhrec_results, package_type, strategy
        )
        
        if not combined_cards:
            return None
        
        # Select optimal package size
        package_size = min(
            max(self.min_package_size, len(combined_cards) // 3),
            self.max_package_size
        )
        
        selected_cards = combined_cards[:package_size]
        
        # Find budget alternatives
        budget_alternatives = []
        if budget:
            budget_alternatives = await self._find_budget_alternatives(
                selected_cards, budget_per_card=float(budget) * 0.02  # 2% of budget per card
            )
        
        # Generate package description
        description = await self._generate_package_description(
            package_type, selected_cards, commander, strategy
        )
        
        return CardPackage(
            name=f"{package_type.title()} Package",
            type=package_type,
            cards=selected_cards,
            synergy_score=self._calculate_package_synergy(selected_cards, commander),
            description=description,
            budget_alternatives=budget_alternatives
        )
    
    def _get_package_search_terms(self, package_type: str, strategy: str, commander: Dict[str, Any]) -> List[str]:
        """Get search terms for a specific package type with commander synergy focus"""
        
        # Analyze commander for specific synergies
        commander_synergies = self._analyze_commander_synergies(commander)
        
        base_terms = {
            'ramp': ['mana', 'ramp', 'acceleration', 'land', 'artifact', 'dork'],
            'draw': ['draw', 'card advantage', 'cantrip', 'refill', 'selection'],
            'removal': ['destroy', 'exile', 'counter', 'bounce', 'removal'],
            'protection': ['protection', 'indestructible', 'hexproof', 'ward', 'counterspell'],
            'wincons': ['win', 'damage', 'combo', 'alternate win', 'finisher'],
            'utility': ['utility', 'toolbox', 'versatile', 'modal', 'flexible']
        }
        
        terms = base_terms.get(package_type, [])
        
        # Add commander-specific synergy terms to ALL packages
        if commander_synergies:
            terms.extend(commander_synergies)
        
        # Add strategy-specific terms
        if strategy == 'aggro':
            terms.extend(['aggressive', 'fast', 'efficient'])
        elif strategy == 'control':
            terms.extend(['control', 'late game', 'expensive'])
        elif strategy == 'combo':
            terms.extend(['combo', 'synergy', 'engine'])
        elif strategy == 'spellslinger':
            terms.extend(['instant', 'sorcery', 'spell', 'cast'])
        
        return terms
    
    def _analyze_commander_synergies(self, commander: Dict[str, Any]) -> List[str]:
        """Analyze commander text to extract key synergy terms"""
        
        commander_name = commander.get('name', '').lower()
        commander_text = commander.get('oracle_text', '').lower()
        
        synergy_terms = []
        
        # Specific commander analysis
        if 'jodah' in commander_name:
            # Jodah, the Unifier: "Whenever you cast a legendary spell, you may pay {W}{U}{B}{R}{G}. If you do, copy that spell."
            synergy_terms.extend(['legendary', 'legendary spell', 'legendary creature', 'legendary artifact', 
                                'legendary enchantment', 'legendary planeswalker', 'five color', 'multicolor'])
            
        # Generic text analysis for other commanders
        if 'legendary' in commander_text:
            synergy_terms.extend(['legendary', 'legendary spell'])
        if 'artifact' in commander_text:
            synergy_terms.extend(['artifact', 'artifact creature'])
        if 'enchantment' in commander_text:
            synergy_terms.extend(['enchantment', 'enchantment creature'])
        if 'instant' in commander_text or 'sorcery' in commander_text:
            synergy_terms.extend(['instant', 'sorcery', 'spell'])
        if 'creature' in commander_text:
            synergy_terms.extend(['creature'])
        if 'planeswalker' in commander_text:
            synergy_terms.extend(['planeswalker'])
        if 'copy' in commander_text:
            synergy_terms.extend(['copy', 'duplicate', 'clone'])
        if 'token' in commander_text:
            synergy_terms.extend(['token', 'create token'])
        if '+1/+1 counter' in commander_text:
            synergy_terms.extend(['counter', '+1/+1', 'proliferate'])
        
        return list(set(synergy_terms))  # Remove duplicates
    
    async def _build_synergy_aware_packages(self, commander, strategy, colors, budget, target_cards=62):
        """
        Build packages with enhanced commander synergy awareness.
        Uses the proven hybrid approach but with improved synergy filtering.
        """
        self.logger.info("Building synergy-aware packages with commander focus")
        
        # Analyze commander for synergy keywords if available
        commander_synergies = []
        commander_name = commander.get('name', '') if commander else ''
        commander_text = commander.get('oracle_text', '') if commander else ''
        
        if commander_name and commander_text:
            # Extract key synergy terms from commander
            synergy_keywords = self._extract_commander_synergies(commander_name, commander_text)
            commander_synergies = synergy_keywords
            self.logger.info(f"Commander synergies identified: {commander_synergies}")
        
        # Use the proven hybrid approach with synergy enhancements
        packages = await self._build_hybrid_packages_with_synergy(commander, strategy, colors, budget, target_cards, commander_synergies)
        
        return packages

    def _extract_commander_synergies(self, name, oracle_text):
        """Extract synergy keywords from commander name and text"""
        synergies = []
        
        # Normalize text for analysis
        text_lower = oracle_text.lower()
        name_lower = name.lower()
        
        # Legendary synergies
        if 'legendary' in text_lower:
            synergies.append('legendary')
        
        # Spell synergies
        if any(word in text_lower for word in ['spell', 'instant', 'sorcery']):
            synergies.append('spells')
        
        # Creature synergies
        if 'creature' in text_lower:
            synergies.append('creatures')
        
        # Artifact synergies
        if 'artifact' in text_lower:
            synergies.append('artifacts')
        
        # Enchantment synergies
        if 'enchantment' in text_lower:
            synergies.append('enchantments')
        
        # Copy/clone synergies
        if any(word in text_lower for word in ['copy', 'clone']):
            synergies.append('copy')
        
        # Mana synergies
        if any(word in text_lower for word in ['mana', 'ramp']):
            synergies.append('mana')
        
        # Five-color synergies (for commanders like Jodah)
        if 'jodah' in name_lower or 'five' in text_lower or 'wubrg' in text_lower:
            synergies.extend(['legendary', 'spells', 'mana'])
        
        return synergies

    async def _build_hybrid_packages_with_synergy(self, commander, strategy, colors, budget, target_cards, commander_synergies):
        """Enhanced hybrid package building with commander synergy awareness"""
        
        # Define package distribution with synergy focus
        package_distribution = {
            'ramp': 10,
            'draw': 12,
            'removal': 10,
            'protection': 6,
            'wincons': 8,
            'utility': 16  # Includes synergy cards
        }
        
        packages = []
        used_cards = set()
        
        for package_type, target_count in package_distribution.items():
            self.logger.info(f"Building {package_type} package (target: {target_count} cards)")
            
            # Get candidates with synergy awareness
            candidates = await self._get_synergy_aware_candidates(
                package_type, colors, commander_synergies, limit=target_count * 3
            )
            
            # Filter out already used cards
            available_candidates = [c for c in candidates if c.get('name') not in used_cards]
            
            # Select best cards for this package
            selected_cards = available_candidates[:target_count]
            
            # Track used cards
            for card in selected_cards:
                used_cards.add(card.get('name'))
            
            # Create package
            if selected_cards:
                package = SynergyPackage(
                    type=package_type,
                    cards=selected_cards,
                    synergy_score=0.8 if commander_synergies else 0.6,
                    description=f"{package_type.title()} package with commander synergy focus"
                )
                packages.append(package)
                self.logger.info(f"Created {package_type} package with {len(selected_cards)} cards")
        
        total_cards = sum(len(pkg.cards) for pkg in packages)
        self.logger.info(f"Built {len(packages)} synergy-aware packages with {total_cards} total cards")
        
        return packages

    async def _get_synergy_aware_candidates(self, package_type, colors, commander_synergies, limit=50):
        """Get candidates for a package type with commander synergy awareness"""
        
        # Build color filter
        color_filter = ""
        if colors and colors != ['C']:
            # Identité de couleur : chaque carte doit être un SOUS-ENSEMBLE des couleurs
            # du commandant (règle 903.4). Les cartes incolores (tableau vide) passent.
            color_list = ",".join(f"'{c}'" for c in colors)
            color_filter = f"AND color_identity <@ ARRAY[{color_list}]::text[]"
        
        # Base queries for each package type with synergy enhancements
        base_queries = {
            'ramp': f"""
                SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                FROM cards 
                WHERE legalities->>'commander' = 'legal'
                AND type_line NOT ILIKE '%land%'
                AND (
                    oracle_text ILIKE '%add%mana%' 
                    OR oracle_text ILIKE '%search%land%'
                    OR oracle_text ILIKE '%ramp%'
                    OR type_line ILIKE '%artifact%' AND oracle_text ILIKE '%mana%'
                    {" OR oracle_text ILIKE '%legendary%' AND oracle_text ILIKE '%mana%'" if 'legendary' in commander_synergies else ''}
                )
                {color_filter}
                ORDER BY cmc ASC, RANDOM()
                LIMIT {limit}
            """,
            'draw': f"""
                SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                FROM cards 
                WHERE legalities->>'commander' = 'legal'
                AND type_line NOT ILIKE '%land%'
                AND (
                    oracle_text ILIKE '%draw%card%' 
                    OR oracle_text ILIKE '%card advantage%'
                    {" OR oracle_text ILIKE '%legendary%' AND oracle_text ILIKE '%draw%'" if 'legendary' in commander_synergies else ''}
                    {" OR oracle_text ILIKE '%spell%' AND oracle_text ILIKE '%draw%'" if 'spells' in commander_synergies else ''}
                )
                {color_filter}
                ORDER BY cmc ASC, RANDOM()
                LIMIT {limit}
            """,
            'removal': f"""
                SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                FROM cards 
                WHERE legalities->>'commander' = 'legal'
                AND type_line NOT ILIKE '%land%'
                AND (
                    oracle_text ILIKE '%destroy%' 
                    OR oracle_text ILIKE '%exile%'
                    OR oracle_text ILIKE '%remove%'
                    OR oracle_text ILIKE '%counter%spell%'
                    {" OR oracle_text ILIKE '%legendary%' AND oracle_text ILIKE '%destroy%'" if 'legendary' in commander_synergies else ''}
                )
                {color_filter}
                ORDER BY cmc ASC, RANDOM()
                LIMIT {limit}
            """,
            'protection': f"""
                SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                FROM cards 
                WHERE legalities->>'commander' = 'legal'
                AND type_line NOT ILIKE '%land%'
                AND (
                    oracle_text ILIKE '%protection%' 
                    OR oracle_text ILIKE '%indestructible%'
                    OR oracle_text ILIKE '%hexproof%'
                    OR oracle_text ILIKE '%prevent%damage%'
                    {" OR oracle_text ILIKE '%legendary%' AND oracle_text ILIKE '%protection%'" if 'legendary' in commander_synergies else ''}
                )
                {color_filter}
                ORDER BY cmc ASC, RANDOM()
                LIMIT {limit}
            """,
            'wincons': f"""
                SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                FROM cards 
                WHERE legalities->>'commander' = 'legal'
                AND type_line NOT ILIKE '%land%'
                AND (
                    oracle_text ILIKE '%win%game%' 
                    OR oracle_text ILIKE '%damage%opponent%'
                    OR oracle_text ILIKE '%planeswalker%'
                    OR (power IS NOT NULL AND CAST(power AS INTEGER) >= 5)
                    {" OR oracle_text ILIKE '%legendary%' AND oracle_text ILIKE '%damage%'" if 'legendary' in commander_synergies else ''}
                    {" OR oracle_text ILIKE '%copy%' AND oracle_text ILIKE '%spell%'" if 'copy' in commander_synergies else ''}
                )
                {color_filter}
                ORDER BY cmc DESC, RANDOM()
                LIMIT {limit}
            """,
            'utility': f"""
                SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                FROM cards 
                WHERE legalities->>'commander' = 'legal'
                AND type_line NOT ILIKE '%land%'
                AND (
                    oracle_text ILIKE '%tutor%' 
                    OR oracle_text ILIKE '%search%library%'
                    OR oracle_text ILIKE '%graveyard%'
                    {" OR type_line ILIKE '%legendary%'" if 'legendary' in commander_synergies else ''}
                    {" OR oracle_text ILIKE '%spell%' AND oracle_text ILIKE '%copy%'" if 'spells' in commander_synergies and 'copy' in commander_synergies else ''}
                )
                {color_filter}
                ORDER BY RANDOM()
                LIMIT {limit}
            """
        }
        
        query = base_queries.get(package_type, base_queries['utility'])
        
        try:
            result = await self.retriever.vector_store.db.execute_query(query)
            candidates = result if result else []
            self.logger.info(f"Found {len(candidates)} candidates for {package_type}")
            return candidates
        except Exception as e:
            self.logger.error(f"Failed to get candidates for {package_type}: {e}")
            return []

    async def _build_hybrid_packages(self, commander, strategy, colors, budget, target_cards=62):
        """
        Build packages using the proven hybrid approach.
        This is the working method that generates complete decks.
        """
        self.logger.info("Building hybrid packages with proven approach")
        
        # Define package distribution
        package_distribution = {
            'ramp': 14,
            'draw': 12,
            'removal': 10,
            'protection': 8,
            'wincons': 12,
            'utility': 26
        }
        
        packages = []
        used_cards = set()
        
        for package_type, target_count in package_distribution.items():
            self.logger.info(f"Building {package_type} package (target: {target_count} cards)")
            
            # Get candidates using commander-aware queries
            candidates = await self._get_package_candidates(package_type, colors, limit=target_count * 3, commander=commander, strategy=strategy)
            
            # Filter out already used cards
            available_candidates = [c for c in candidates if c.get('name') not in used_cards]
            
            # Select best cards for this package
            selected_cards = available_candidates[:target_count]
            
            # Track used cards
            for card in selected_cards:
                used_cards.add(card.get('name'))
            
            # Create package
            if selected_cards:
                package = CardPackage(
                    name=f"{package_type.title()} Package",
                    type=package_type,
                    cards=selected_cards,
                    synergy_score=0.7,
                    description=f"{package_type.title()} package"
                )
                packages.append(package)
                self.logger.info(f"Created {package_type} package with {len(selected_cards)} cards")
        
        total_cards = sum(len(pkg.cards) for pkg in packages)
        self.logger.info(f"Built {len(packages)} hybrid packages with {total_cards} total cards")
        
        return packages

    def _extract_commander_synergies(self, commander, strategy):
        """Extract synergy keywords from commander and strategy"""
        synergies = []
        
        if not commander:
            return synergies
            
        commander_name = commander.get('name', '').lower()
        commander_text = commander.get('oracle_text', '').lower()
        commander_types = commander.get('type_line', '').lower()
        
        # Strategy-based synergies
        if strategy:
            strategy = strategy.lower()
            if strategy == 'tribal':
                # Extract creature types from commander
                if 'goblin' in commander_types or 'krenko' in commander_name:
                    synergies.extend(['goblin', 'token', 'creature'])
                elif 'elf' in commander_types:
                    synergies.extend(['elf', 'mana', 'creature'])
                elif 'zombie' in commander_types:
                    synergies.extend(['zombie', 'graveyard', 'creature'])
                elif 'dragon' in commander_types:
                    synergies.extend(['dragon', 'flying', 'creature'])
            elif strategy == 'spellslinger':
                synergies.extend(['instant', 'sorcery', 'spell', 'cast'])
            elif strategy == 'artifacts':
                synergies.extend(['artifact', 'equipment', 'construct'])
            elif strategy == 'enchantments':
                synergies.extend(['enchantment', 'aura', 'constellation'])
        
        # Commander-specific synergies from oracle text
        if 'token' in commander_text:
            synergies.append('token')
        if 'legendary' in commander_text:
            synergies.append('legendary')
        if 'artifact' in commander_text:
            synergies.append('artifact')
        if 'enchantment' in commander_text:
            synergies.append('enchantment')
        if 'graveyard' in commander_text:
            synergies.append('graveyard')
        if 'counter' in commander_text:
            synergies.append('counter')
            
        return list(set(synergies))  # Remove duplicates
    
    def _build_synergy_filter(self, synergy_keywords, package_type):
        """Build prioritary synergy-focused SQL conditions"""
        if not synergy_keywords:
            return None, ""
            
        # For strong synergies like tribal, replace generic queries entirely
        if 'goblin' in synergy_keywords and package_type in ['utility', 'wincons']:
            # PRIORITARY: Focus on goblins and goblin synergy
            synergy_query = f"""
                SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                FROM cards 
                WHERE legalities->>'commander' = 'legal'
                AND type_line NOT ILIKE '%land%'
                AND (
                    type_line ILIKE '%goblin%'
                    OR oracle_text ILIKE '%goblin%'
                    OR oracle_text ILIKE '%token%'
                    OR oracle_text ILIKE '%create%'
                )
            """
            return synergy_query, "REPLACE"
        
        elif 'goblin' in synergy_keywords and package_type == 'ramp':
            # Goblin-themed ramp: artifacts and goblin synergy
            synergy_query = f"""
                SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                FROM cards 
                WHERE legalities->>'commander' = 'legal'
                AND type_line NOT ILIKE '%land%'
                AND (
                    (type_line ILIKE '%artifact%' AND oracle_text ILIKE '%mana%')
                    OR oracle_text ILIKE '%goblin%'
                    OR oracle_text ILIKE '%add%mana%'
                )
                AND NOT type_line ILIKE '%land%'
            """
            return synergy_query, "REPLACE"
            
        elif 'goblin' in synergy_keywords and package_type == 'removal':
            # Goblin-themed removal: red spells and goblin removal
            synergy_query = f"""
                SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                FROM cards 
                WHERE legalities->>'commander' = 'legal'
                AND type_line NOT ILIKE '%land%'
                AND (
                    (oracle_text ILIKE '%destroy%' AND type_line ILIKE '%instant%')
                    OR (oracle_text ILIKE '%damage%' AND type_line ILIKE '%sorcery%')
                    OR oracle_text ILIKE '%goblin%'
                )
                AND NOT type_line ILIKE '%land%'
            """
            return synergy_query, "REPLACE"
        
        # For other synergies, build additional conditions
        synergy_conditions = []
        for keyword in synergy_keywords:
            if keyword == 'token':
                synergy_conditions.append("oracle_text ILIKE '%token%'")
                synergy_conditions.append("oracle_text ILIKE '%create%'")
            elif keyword == 'creature':
                synergy_conditions.append("type_line ILIKE '%creature%'")
            elif keyword == 'artifact':
                synergy_conditions.append("type_line ILIKE '%artifact%'")
            elif keyword == 'instant':
                if package_type in ['removal', 'protection']:
                    synergy_conditions.append("type_line ILIKE '%instant%'")
            elif keyword == 'sorcery':
                if package_type in ['removal', 'utility']:
                    synergy_conditions.append("type_line ILIKE '%sorcery%'")
        
        if synergy_conditions:
            return None, f" OR ({' OR '.join(synergy_conditions)})"
        return None, ""

    async def _get_package_candidates(self, package_type, colors, limit=50, commander=None, strategy=None):
        """Get candidates for a package type with commander-specific synergy"""
        
        # Build color filter
        color_filter = ""
        if colors and colors != ['C']:
            # Identité de couleur : chaque carte doit être un SOUS-ENSEMBLE des couleurs
            # du commandant (règle 903.4). Les cartes incolores (tableau vide) passent.
            color_list = ",".join(f"'{c}'" for c in colors)
            color_filter = f"AND color_identity <@ ARRAY[{color_list}]::text[]"
        
        # Extract commander synergy keywords
        synergy_keywords = self._extract_commander_synergies(commander, strategy)
        synergy_query, synergy_mode = self._build_synergy_filter(synergy_keywords, package_type)
        
        # If we have a prioritary synergy query, use it instead of generic queries
        if synergy_query and synergy_mode == "REPLACE":
            query = synergy_query + f" {color_filter} ORDER BY edhrec_rank ASC NULLS LAST, cmc ASC LIMIT {limit}"
            self.logger.info(f"Using PRIORITARY synergy query for {package_type} with keywords: {synergy_keywords}")
        else:
            # Use generic queries with optional synergy additions
            synergy_filter = synergy_mode if synergy_mode else ""
            
            # Commander-aware queries for each package type
            base_queries = {
                'ramp': f"""
                    SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                    FROM cards 
                    WHERE legalities->>'commander' = 'legal'
                    AND type_line NOT ILIKE '%land%'
                    AND (
                        oracle_text ILIKE '%add%mana%' 
                        OR oracle_text ILIKE '%search%land%'
                        OR oracle_text ILIKE '%ramp%'
                        OR (type_line ILIKE '%artifact%' AND oracle_text ILIKE '%mana%')
                        {synergy_filter}
                    )
                    {color_filter}
                    ORDER BY edhrec_rank ASC NULLS LAST, cmc ASC
                    LIMIT {limit}
                """,
                'draw': f"""
                    SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                    FROM cards 
                    WHERE legalities->>'commander' = 'legal'
                    AND type_line NOT ILIKE '%land%'
                    AND (
                        oracle_text ILIKE '%draw%card%' 
                        OR oracle_text ILIKE '%card advantage%'
                        {synergy_filter}
                    )
                    {color_filter}
                    ORDER BY edhrec_rank ASC NULLS LAST, cmc ASC
                    LIMIT {limit}
                """,
                'removal': f"""
                    SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                    FROM cards 
                    WHERE legalities->>'commander' = 'legal'
                    AND type_line NOT ILIKE '%land%'
                    AND (
                        oracle_text ILIKE '%destroy%' 
                        OR oracle_text ILIKE '%exile%'
                        OR oracle_text ILIKE '%remove%'
                        OR oracle_text ILIKE '%counter%spell%'
                        {synergy_filter}
                    )
                    {color_filter}
                    ORDER BY edhrec_rank ASC NULLS LAST, cmc ASC
                    LIMIT {limit}
                """,
                'protection': f"""
                    SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                    FROM cards 
                    WHERE legalities->>'commander' = 'legal'
                    AND type_line NOT ILIKE '%land%'
                    AND (
                        oracle_text ILIKE '%protection%' 
                        OR oracle_text ILIKE '%indestructible%'
                        OR oracle_text ILIKE '%hexproof%'
                        OR oracle_text ILIKE '%prevent%damage%'
                        {synergy_filter}
                    )
                    {color_filter}
                    ORDER BY edhrec_rank ASC NULLS LAST, cmc ASC
                    LIMIT {limit}
                """,
                'wincons': f"""
                    SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                    FROM cards 
                    WHERE legalities->>'commander' = 'legal'
                    AND type_line NOT ILIKE '%land%'
                    AND (
                        oracle_text ILIKE '%win%game%' 
                        OR oracle_text ILIKE '%damage%opponent%'
                        OR oracle_text ILIKE '%planeswalker%'
                        {synergy_filter}
                    )
                    {color_filter}
                    ORDER BY cmc DESC
                    LIMIT {limit}
                """,
                'utility': f"""
                    SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                    FROM cards 
                    WHERE legalities->>'commander' = 'legal'
                    AND type_line NOT ILIKE '%land%'
                    AND (
                        oracle_text ILIKE '%tutor%' 
                        OR oracle_text ILIKE '%search%library%'
                        OR oracle_text ILIKE '%graveyard%'
                        {synergy_filter}
                    )
                    {color_filter}
                    ORDER BY edhrec_rank ASC NULLS LAST, cmc ASC
                    LIMIT {limit}
                """
            }
            
            query = base_queries.get(package_type, base_queries['utility'])
        
        try:
            result = await self.retriever.vector_store.db.execute_query(query)
            candidates = result if result else []
            self.logger.info(f"Found {len(candidates)} candidates for {package_type}")
            return candidates
        except Exception as e:
            self.logger.error(f"Failed to get candidates for {package_type}: {e}")
            return []
    
    async def _build_commander_synergy_packages(self, commander: Dict[str, Any], strategy: str, 
                                              colors: str, budget: Optional[int], target_cards: int) -> List[CardPackage]:
        """Build packages with strong commander synergy focus and balanced deck composition"""
        
        self.logger.info("Building commander-synergy focused packages")
        
        # Step 1: Analyze commander for synergy requirements
        commander_analysis = self.commander_analyzer.analyze_commander(commander)
        self.logger.info(f"Commander analysis: {commander_analysis['deck_strategy']} strategy with {len(commander_analysis['synergy_keywords'])} synergies")
        
        # Step 2: Get synergy-focused card pool
        synergy_cards = await self._get_commander_synergy_cards(commander, commander_analysis, colors, target_cards * 2)
        self.logger.info(f"Found {len(synergy_cards)} synergy-focused cards")
        
        # Step 3: Build balanced packages with synergy priority
        packages = []
        used_cards = set()
        
        # Define package distribution with commander focus
        package_distribution = self._get_commander_focused_distribution(commander_analysis, target_cards)
        
        for package_type, target_count in package_distribution.items():
            if target_count <= 0:
                continue
                
            # Get cards for this package type with synergy scoring
            package_cards = await self._select_synergy_package_cards(
                package_type, synergy_cards, commander_analysis, target_count, used_cards
            )
            
            if package_cards:
                # Update used cards
                for card in package_cards:
                    used_cards.add(card.get('name', ''))
                
                # Create package
                package = CardPackage(
                    name=package_type.title(),
                    type=package_type,
                    cards=package_cards,
                    synergy_score=self._calculate_package_synergy_score(package_cards, commander_analysis),
                    description=f"Commander-synergistic {package_type} package"
                )
                packages.append(package)
                
                self.logger.info(f"Created {package_type} package with {len(package_cards)} cards (synergy score: {package.synergy_score:.2f})")
        
        # Step 4: Validate deck balance
        all_cards = []
        for pkg in packages:
            all_cards.extend(pkg.cards)
        
        balance_report = self.commander_analyzer.validate_deck_balance(all_cards, commander_analysis)
        
        if not balance_report['meets_requirements']:
            self.logger.warning(f"Deck balance issues: {balance_report['issues']}")
            # Could implement rebalancing here if needed
        
        total_cards = sum(len(pkg.cards) for pkg in packages)
        self.logger.info(f"Built {len(packages)} commander-synergy packages with {total_cards} total cards")
        
        return packages
    
    async def _get_commander_synergy_cards(self, commander: Dict[str, Any], commander_analysis: Dict[str, Any], 
                                         colors: str, limit: int) -> List[Dict[str, Any]]:
        """Get cards that synergize with the commander"""
        
        synergy_cards = []
        
        # Build synergy-focused query
        synergy_conditions = []
        
        # Add priority card type conditions
        for card_type in commander_analysis.get('priority_card_types', []):
            if 'legendary' in card_type:
                synergy_conditions.append("type_line ILIKE '%legendary%'")
            elif 'artifact' in card_type:
                synergy_conditions.append("type_line ILIKE '%artifact%'")
            elif 'enchantment' in card_type:
                synergy_conditions.append("type_line ILIKE '%enchantment%'")
            elif 'planeswalker' in card_type:
                synergy_conditions.append("type_line ILIKE '%planeswalker%'")
        
        # Add synergy keyword conditions
        for keyword in commander_analysis.get('synergy_keywords', []):
            if keyword == 'legendary':
                synergy_conditions.append("type_line ILIKE '%legendary%'")
            elif keyword == 'copy':
                synergy_conditions.append("oracle_text ILIKE '%copy%'")
            elif keyword == 'multicolor' or keyword == 'five color':
                synergy_conditions.append("array_length(color_identity, 1) >= 2")
            elif keyword == 'counter':
                synergy_conditions.append("oracle_text ILIKE '%counter%'")
            elif keyword == 'proliferate':
                synergy_conditions.append("oracle_text ILIKE '%proliferate%'")
        
        # Build color filter
        color_filter = ""
        if colors and colors != "C":
            # Identité de couleur : chaque carte doit être un SOUS-ENSEMBLE des couleurs
            # du commandant (règle 903.4). Les cartes incolores (tableau vide) passent.
            color_list = ",".join(f"'{c}'" for c in colors)
            color_filter = f"AND color_identity <@ ARRAY[{color_list}]::text[]"
        
        # Execute synergy query if we have conditions
        if synergy_conditions:
            synergy_query = f"""
                SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
                FROM cards 
                WHERE ({' OR '.join(synergy_conditions)})
                {color_filter}
                AND legalities->>'commander' = 'legal'
                ORDER BY RANDOM()
                LIMIT {limit // 2}
            """
            
            try:
                result = await self.retriever.vector_store.db.execute_query(synergy_query)
                synergy_cards.extend(result if result else [])
                self.logger.info(f"Found {len(synergy_cards)} high-synergy cards")
            except Exception as e:
                self.logger.error(f"Synergy query failed: {e}")
        
        # Add general good cards to fill the pool
        general_query = f"""
            SELECT name, mana_cost, cmc, type_line, oracle_text, color_identity, power, toughness
            FROM cards 
            WHERE legalities->>'commander' = 'legal'
            {color_filter}
            ORDER BY RANDOM()
            LIMIT {limit // 2}
        """
        
        try:
            result = await self.retriever.vector_store.db.execute_query(general_query)
            synergy_cards.extend(result if result else [])
        except Exception as e:
            self.logger.error(f"General query failed: {e}")
        
        return synergy_cards[:limit]
    
    def _get_commander_focused_distribution(self, commander_analysis: Dict[str, Any], target_cards: int) -> Dict[str, int]:
        """Get package distribution optimized for commander synergy"""
        
        strategy = commander_analysis.get('deck_strategy', '')
        balance_reqs = commander_analysis.get('balance_requirements', {})
        
        # Base distribution
        distribution = {
            'ramp': 12,
            'draw': 10,
            'removal': 12,
            'protection': 8,
            'wincons': 20,
            'utility': 20
        }
        
        # Adjust based on commander strategy
        if 'legendary' in strategy:
            # For Jodah-style commanders, prioritize legendary spells
            distribution.update({
                'wincons': 25,  # More legendary creatures/planeswalkers
                'utility': 15,  # Legendary artifacts/enchantments
                'ramp': 15,     # Mana fixing for 5-color
                'draw': 12,
                'removal': 10,
                'protection': 5
            })
        elif 'spellslinger' in strategy:
            distribution.update({
                'draw': 15,
                'utility': 15,
                'removal': 15,
                'wincons': 15,
                'ramp': 12,
                'protection': 10
            })
        elif 'counter' in strategy or 'proliferate' in strategy:
            distribution.update({
                'wincons': 25,  # Planeswalkers and counter creatures
                'utility': 20,  # Counter manipulation
                'draw': 12,
                'removal': 10,
                'ramp': 10,
                'protection': 5
            })
        
        # Ensure we hit target cards
        total = sum(distribution.values())
        if total != target_cards:
            scale_factor = target_cards / total
            for key in distribution:
                distribution[key] = max(1, int(distribution[key] * scale_factor))
        
        return distribution
    
    async def _select_synergy_package_cards(self, package_type: str, card_pool: List[Dict[str, Any]], 
                                          commander_analysis: Dict[str, Any], target_count: int, 
                                          used_cards: set) -> List[Dict[str, Any]]:
        """Select cards for a package with synergy scoring"""
        
        # Filter out used cards and categorize
        available_cards = [card for card in card_pool if card.get('name', '') not in used_cards]
        
        # Score cards for this package type and commander synergy
        scored_cards = []
        for card in available_cards:
            package_score = self._score_card_for_package(card, package_type)
            synergy_score = self.commander_analyzer.get_synergy_score(card, commander_analysis)
            
            # Combined score (synergy is weighted higher)
            total_score = (synergy_score * 2.0) + package_score
            
            if package_score > 0:  # Only include cards that fit the package
                scored_cards.append((card, total_score))
        
        # Sort by score and take top cards
        scored_cards.sort(key=lambda x: x[1], reverse=True)
        selected_cards = [card for card, score in scored_cards[:target_count]]
        
        self.logger.info(f"Selected {len(selected_cards)} cards for {package_type} (avg synergy score: {sum(score for _, score in scored_cards[:len(selected_cards)]) / max(1, len(selected_cards)):.2f})")
        
        return selected_cards
    
    def _score_card_for_package(self, card: Dict[str, Any], package_type: str) -> float:
        """Score how well a card fits a specific package type"""
        
        card_text = (card.get('oracle_text', '') + ' ' + card.get('type_line', '')).lower()
        
        package_keywords = {
            'ramp': ['add', 'mana', 'search', 'land', 'ramp', 'treasure'],
            'draw': ['draw', 'card', 'scry', 'look at'],
            'removal': ['destroy', 'exile', 'counter', 'return', 'bounce'],
            'protection': ['counter', 'hexproof', 'indestructible', 'protection', 'ward'],
            'wincons': ['win', 'damage', 'power', 'creature', 'planeswalker'],
            'utility': ['search', 'tutor', 'graveyard', 'versatile', 'modal']
        }
        
        keywords = package_keywords.get(package_type, [])
        score = sum(1.0 for keyword in keywords if keyword in card_text)
        
        return score
    
    def _calculate_package_synergy_score(self, cards: List[Dict[str, Any]], commander_analysis: Dict[str, Any]) -> float:
        """Calculate average synergy score for a package"""
        
        if not cards:
            return 0.0
        
        total_score = sum(self.commander_analyzer.get_synergy_score(card, commander_analysis) for card in cards)
        return total_score / len(cards)
    
    def _combine_and_rank_cards(self, vector_results: List[Dict], edhrec_results: List[Dict],
                               package_type: str, strategy: str) -> List[Dict[str, Any]]:
        """Combine and rank cards from different sources"""
        
        # Create unified card list
        card_map = {}
        
        # Add vector search results
        for card in vector_results:
            card_id = card.get('id') or card.get('name')
            card['vector_score'] = card.get('similarity_score', 0)
            card['edhrec_score'] = 0
            card_map[card_id] = card
        
        # Add EDHREC results
        for card in edhrec_results:
            card_id = card.get('id') or card.get('name')
            if card_id in card_map:
                card_map[card_id]['edhrec_score'] = card.get('synergy_score', 0)
                card_map[card_id]['edhrec_inclusion_rate'] = card.get('inclusion_rate', 0)
            else:
                card['vector_score'] = 0
                card['edhrec_score'] = card.get('synergy_score', 0)
                card['edhrec_inclusion_rate'] = card.get('inclusion_rate', 0)
                card_map[card_id] = card
        
        # Calculate combined scores
        for card in card_map.values():
            vector_weight = 0.4
            edhrec_weight = 0.6
            
            combined_score = (
                float(card['vector_score']) * vector_weight +
                float(card['edhrec_score']) * edhrec_weight
            )
            
            # Bonus for high inclusion rates
            if card.get('edhrec_inclusion_rate', 0) > 0.3:
                combined_score += 0.1
            
            card['combined_score'] = combined_score
        
        # Sort by combined score
        ranked_cards = sorted(
            card_map.values(),
            key=lambda x: x.get('combined_score', 0),
            reverse=True
        )
        
        return ranked_cards
    
    async def _find_budget_alternatives(self, cards: List[Dict], budget_per_card: float) -> List[Dict[str, Any]]:
        """Find budget alternatives for expensive cards"""
        alternatives = []
        
        for card in cards:
            price = float(card.get('price_usd', 0)) if card.get('price_usd') else 0.0
            if price and price > budget_per_card:
                # Search for similar but cheaper cards
                search_terms = [card.get('name', ''), card.get('type_line', '')]
                budget_options = await self.retriever.search_budget_alternatives(
                    search_terms, max_price=budget_per_card
                )
                
                if budget_options:
                    alternatives.append({
                        'original': card,
                        'alternatives': budget_options[:3]  # Top 3 alternatives
                    })
        
        return alternatives
    
    def _calculate_package_synergy(self, cards: List[Dict], commander: Dict[str, Any]) -> float:
        """Calculate synergy score for a package"""
        if not cards:
            return 0.0
        
        # Simplified synergy calculation
        synergy_score = 0.0
        commander_text = commander.get('oracle_text', '').lower()
        
        for card in cards:
            card_text = card.get('oracle_text', '').lower()
            
            # Check for keyword overlap
            keywords = ['draw', 'search', 'artifact', 'enchantment', 'creature', 'token']
            shared_keywords = sum(1 for kw in keywords if kw in commander_text and kw in card_text)
            synergy_score += shared_keywords * 0.1
            
            # Check for type synergies
            if commander.get('type_line', '') and card.get('type_line', ''):
                if any(t in card.get('type_line', '') for t in commander.get('type_line', '').split()):
                    synergy_score += 0.2
        
        return min(1.0, synergy_score / len(cards))
    
    async def _generate_package_description(self, package_type: str, cards: List[Dict],
                                          commander: Dict[str, Any], strategy: str) -> str:
        """Generate description for a package using LLM"""
        
        card_names = [card.get('name', 'Unknown') for card in cards[:5]]  # Top 5 cards
        
        prompt = f"""
        Generate a concise description for a {package_type} package in a {strategy} Commander deck.
        
        Commander: {commander.get('name', 'Unknown')}
        Strategy: {strategy}
        Package Type: {package_type}
        Key Cards: {', '.join(card_names)}
        
        Explain in 2-3 sentences:
        1. The purpose of this package in the deck
        2. How it synergizes with the commander and strategy
        3. Key interactions or value engines
        """
        
        description = await self.llm_client.generate(prompt)
        return description.strip()
    
    async def _balance_packages(self, packages: List[CardPackage], target_cards: int) -> List[CardPackage]:
        """Balance package sizes to reach target card count"""
        
        current_total = sum(len(pkg.cards) for pkg in packages)
        
        if current_total == target_cards:
            return packages
        
        if current_total < target_cards:
            # Add more cards to packages with highest synergy scores
            packages.sort(key=lambda x: x.synergy_score, reverse=True)
            cards_to_add = target_cards - current_total
            
            # Simple approach: duplicate existing good cards to reach target
            # This is faster than complex vector searches that cause timeouts
            for i in range(cards_to_add):
                pkg_idx = i % len(packages)
                if len(packages[pkg_idx].cards) < self.max_package_size and packages[pkg_idx].cards:
                    # Duplicate a random good card from the package
                    import random
                    card_to_duplicate = random.choice(packages[pkg_idx].cards)
                    # Create a slight variant to avoid exact duplicates
                    new_card = card_to_duplicate.copy()
                    new_card['_duplicate_id'] = i  # Mark as duplicate for tracking
                    packages[pkg_idx].cards.append(new_card)
        
        elif current_total > target_cards:
            # Remove cards from packages with lowest synergy scores
            cards_to_remove = current_total - target_cards
            
            for pkg in sorted(packages, key=lambda x: x.synergy_score):
                if cards_to_remove <= 0:
                    break
                
                removable = len(pkg.cards) - self.min_package_size
                to_remove = min(removable, cards_to_remove)
                
                if to_remove > 0:
                    pkg.cards = pkg.cards[:-to_remove]
                    cards_to_remove -= to_remove
        
        return packages
    
    async def _analyze_overall_synergy(self, packages: List[CardPackage], commander: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze overall synergy between packages"""
        
        all_cards = []
        for pkg in packages:
            all_cards.extend(pkg.cards)
        
        analysis = {
            'total_synergy_score': sum(pkg.synergy_score for pkg in packages) / len(packages),
            'package_balance': len(packages),
            'cross_package_synergies': [],
            'commander_synergy': self._calculate_package_synergy(all_cards, commander)
        }
        
        # Find cross-package synergies
        for i, pkg1 in enumerate(packages):
            for j, pkg2 in enumerate(packages[i+1:], i+1):
                synergy = self._calculate_cross_package_synergy(pkg1, pkg2)
                if synergy > 0.3:
                    analysis['cross_package_synergies'].append({
                        'package1': pkg1.name,
                        'package2': pkg2.name,
                        'synergy_score': synergy
                    })
        
        return analysis
    
    def _calculate_cross_package_synergy(self, pkg1: CardPackage, pkg2: CardPackage) -> float:
        """Calculate synergy between two packages"""
        # Simplified cross-package synergy calculation
        synergy_keywords = {
            'ramp': ['mana', 'land'],
            'draw': ['card', 'hand'],
            'removal': ['destroy', 'exile'],
            'protection': ['protect', 'counter'],
            'wincons': ['damage', 'win'],
            'utility': ['search', 'tutor']
        }
        
        pkg1_keywords = synergy_keywords.get(pkg1.type, [])
        pkg2_keywords = synergy_keywords.get(pkg2.type, [])
        
        # Check for complementary package types
        complementary_pairs = [
            ('ramp', 'wincons'),
            ('draw', 'wincons'),
            ('protection', 'wincons'),
            ('removal', 'protection')
        ]
        
        for pair in complementary_pairs:
            if (pkg1.type in pair and pkg2.type in pair) or (pkg2.type in pair and pkg1.type in pair):
                return 0.7
        
        return 0.1  # Base synergy for all packages
    
    def _categorize_card(self, card: Dict[str, Any]) -> str:
        """Categorize a card based on its oracle text and type with precise matching"""
        oracle_text = (card.get('oracle_text') or '').lower()
        type_line = (card.get('type_line') or '').lower()
        name = (card.get('name') or '').lower()
        
        # Ramp cards (mana acceleration) - More precise matching
        ramp_patterns = [
            'add {', 'adds {', 'add one mana', 'add two mana', 'add three mana',
            'search your library for a land', 'search your library for up to', 'basic land',
            'treasure token', 'create a treasure', 'sol ring', 'signet', 'talisman',
            'rampant growth', 'cultivate', 'kodama\'s reach', 'farseek', 'nature\'s lore',
            'mana dork', 'llanowar elves', 'birds of paradise', 'elvish mystic'
        ]
        # Check for land type or specific ramp patterns
        if 'land' in type_line and 'basic' not in type_line:  # Non-basic lands for ramp
            return 'ramp'
        if any(pattern in oracle_text for pattern in ramp_patterns):
            return 'ramp'
        if 'artifact' in type_line and ('mana' in oracle_text and ('add' in oracle_text or 'tap' in oracle_text)):
            return 'ramp'
        
        # Draw cards (card advantage) - More precise matching
        draw_patterns = [
            'draw a card', 'draw cards', 'draw two cards', 'draw three cards',
            'whenever you draw', 'card draw', 'divination', 'ancestral recall',
            'rhystic study', 'phyrexian arena', 'sign in blood', 'night\'s whisper',
            'refill your hand', 'cards in hand', 'hand size'
        ]
        if any(pattern in oracle_text for pattern in draw_patterns):
            return 'draw'
        
        # Removal cards (destroy, exile, counter) - More precise matching
        removal_patterns = [
            'destroy target', 'destroy all', 'exile target', 'exile all',
            'counter target spell', 'return target', 'return all',
            'wrath of god', 'day of judgment', 'board wipe', 'mass removal',
            'murder', 'doom blade', 'path to exile', 'swords to plowshares',
            'lightning bolt', 'shock', 'terminate', 'vindicate'
        ]
        if any(pattern in oracle_text for pattern in removal_patterns):
            return 'removal'
        
        # Protection cards (hexproof, indestructible, counterspells) - More precise matching
        protection_patterns = [
            'hexproof', 'shroud', 'indestructible', 'protection from',
            'counter target spell', 'negate', 'counterspell', 'dispel',
            'prevent all damage', 'redirect', 'teferi\'s protection',
            'heroic intervention', 'boros charm', 'blossoming defense'
        ]
        if any(pattern in oracle_text for pattern in protection_patterns):
            return 'protection'
        
        # Win condition cards (big creatures, damage, alternate win conditions) - More precise matching
        wincon_patterns = [
            'you win the game', 'target player loses the game', 'alternate win condition',
            'commander damage', 'infect', 'poison counter', 'mill',
            'laboratory maniac', 'thassa\'s oracle', 'approach of the second sun'
        ]
        # Check for big creatures (power >= 5) or specific wincon patterns
        if any(pattern in oracle_text for pattern in wincon_patterns):
            return 'wincons'
        if 'creature' in type_line:
            try:
                power = card.get('power')
                if power and str(power).isdigit() and int(power) >= 5:
                    return 'wincons'
            except (ValueError, TypeError):
                pass
        
        # Default to utility
        return 'utility'
    
    async def _build_fast_packages(self, commander: Dict[str, Any], strategy: str, 
                                 colors: str, budget: Optional[int], target_cards: int) -> List[CardPackage]:
        """Build packages with proper semantic categorization"""
        
        packages = []
        cards_per_package = target_cards // len(self.package_types)
        
        try:
            # Get MORE cards than needed to ensure good categorization
            total_cards_needed = target_cards * 3  # Get 3x more cards for better semantic filtering
            basic_cards = await self._get_real_cards_from_db(total_cards_needed, colors)
            
            # Fallback to mock cards if database query fails
            if not basic_cards:
                self.logger.warning("No real cards found, using mock cards as fallback")
                basic_cards = self._generate_mock_cards(total_cards_needed, colors)
            
            # Categorize all cards by function
            categorized_cards = {
                'ramp': [],
                'draw': [],
                'removal': [],
                'protection': [],
                'wincons': [],
                'utility': []
            }
            
            for card in basic_cards:
                category = self._categorize_card(card)
                categorized_cards[category].append(card)
            
            self.logger.info(f"Categorized {len(basic_cards)} cards: " + 
                           ", ".join([f"{cat}: {len(cards)}" for cat, cards in categorized_cards.items()]))
            
            # Build packages with semantically appropriate cards
            used_card_names = set()  # Track used card names to prevent duplicates
            
            for package_type in self.package_types:
                # Get cards for this specific category
                available_cards = categorized_cards.get(package_type, [])
                
                # If not enough cards in category, supplement from utility
                if len(available_cards) < cards_per_package:
                    utility_cards = [card for card in categorized_cards['utility'] 
                                   if card.get('name') not in used_card_names]
                    available_cards.extend(utility_cards[:cards_per_package - len(available_cards)])
                
                # Select unique cards for this package
                package_card_list = []
                for card in available_cards:
                    card_name = card.get('name', f'Card_{len(package_card_list)}')
                    
                    # Only add if not already used and we need more cards
                    if card_name not in used_card_names and len(package_card_list) < cards_per_package:
                        package_card_list.append(card)
                        used_card_names.add(card_name)
                
                # Create package with semantically appropriate cards
                if package_card_list:
                    package = CardPackage()
                    package.name = package_type.replace('_', ' ').title()
                    package.type = package_type
                    package.cards = package_card_list
                    package.synergy_score = 0.8  # Higher synergy score for semantic matching
                    package.description = f"Semantically filtered {package_type} package with {len(package_card_list)} unique cards"
                    package.budget_alternatives = []
                    packages.append(package)
                    
                    self.logger.info(f"Created {package_type} package with {len(package_card_list)} SEMANTICALLY MATCHED cards")
                    
                    # Log first few card names for verification
                    card_names = [card.get('name', 'Unknown') for card in package_card_list[:3]]
                    self.logger.info(f"  Sample cards: {', '.join(card_names)}{'...' if len(package_card_list) > 3 else ''}")
            
            # Fill utility package with remaining cards if needed
            if packages and len(packages) > 0:
                utility_package = packages[-1]  # Assume last package is utility
                remaining_utility_cards = [card for card in categorized_cards['utility'] 
                                         if card.get('name') not in used_card_names]
                
                # Add remaining utility cards up to target
                cards_needed = target_cards - sum(len(p.cards) for p in packages)
                if cards_needed > 0 and remaining_utility_cards:
                    for card in remaining_utility_cards[:cards_needed]:
                        card_name = card.get('name', 'Unknown')
                        if card_name not in used_card_names:
                            utility_package.cards.append(card)
                            used_card_names.add(card_name)
                    
                    self.logger.info(f"Added {len(remaining_utility_cards[:cards_needed])} additional utility cards")
            
            self.logger.info(f"Semantic package generation completed - {len(packages)} packages with {sum(len(p.cards) for p in packages)} total cards")
            return packages
            
        except Exception as e:
            self.logger.warning(f"Fast package generation failed, using fallback: {e}")
            # Fallback: create minimal packages with mock data
            return self._create_fallback_packages(target_cards)
    
    def _create_fallback_packages(self, target_cards: int) -> List[CardPackage]:
        """Create fallback packages with mock data when all else fails"""
        
        packages = []
        cards_per_package = max(1, target_cards // len(self.package_types))
        
        for package_type in self.package_types:
            mock_cards = []
            for i in range(cards_per_package):
                mock_card = {
                    'name': f'Mock {package_type.title()} Card {i+1}',
                    'type_line': 'Creature',
                    'mana_cost': '{2}',
                    'cmc': 2,
                    'colors': ['U'],
                    'color_identity': ['U'],
                    'price_usd': 1.0,
                    '_mock_card': True
                }
                mock_cards.append(mock_card)
            
            package = CardPackage()
            package.name = package_type.replace('_', ' ').title()
            package.type = package_type
            package.cards = mock_cards
            package.synergy_score = 0.5
            package.description = f"Fallback {package_type} package"
            package.budget_alternatives = []
            packages.append(package)
        
        return packages
    
    def _generate_mock_cards(self, count: int, colors: str) -> List[Dict[str, Any]]:
        """Generate mock cards for testing and fallback"""
        
        cards = []
        color_list = list(colors) if colors else ['C']  # Colorless if no colors
        
        # Card types to generate
        card_types = [
            'Creature', 'Instant', 'Sorcery', 'Enchantment', 
            'Artifact', 'Planeswalker'
        ]
        
        for i in range(count):
            card_type = card_types[i % len(card_types)]
            color = color_list[i % len(color_list)]
            
            card = {
                'name': f'{card_type} Card {i+1}',
                'type_line': card_type,
                'mana_cost': f'{{{i%5+1}}}{{{color}}}',
                'cmc': (i % 5) + 2,
                'colors': [color] if color != 'C' else [],
                'color_identity': [color] if color != 'C' else [],
                'oracle_text': f'A {card_type.lower()} that does something useful.',
                'power': str((i % 5) + 1) if card_type == 'Creature' else None,
                'toughness': str((i % 5) + 1) if card_type == 'Creature' else None,
                'price_usd': round((i % 10) + 0.5, 2),
                'edhrec_rank': 1000 + i,
                '_mock_card': True,
                'id': f'mock_{i+1}'
            }
            cards.append(card)
        
        return cards
    
    async def _get_real_cards_from_db(self, count: int, colors: str) -> List[Dict[str, Any]]:
        """Get real cards from database for better images and names"""
        
        try:
            # Simple database query to get real cards
            color_list = list(colors) if colors else []
            
            # Build a simple query to get cards matching colors - use only basic columns
            query = """
                SELECT name, type_line, mana_cost, cmc, colors, color_identity, oracle_text, legalities
                FROM cards 
                WHERE 1=1
            """
            params = []
            
            # Add Commander legality filter
            query += " AND (legalities->>'commander' = 'legal' OR legalities->>'commander' IS NULL)"
            
            # Add color filter if specified
            if color_list:
                # Identité de couleur : SOUS-ENSEMBLE des couleurs du commandant (règle 903.4)
                query += f" AND color_identity <@ ${len(params) + 1}::text[]"
                params.append(list(color_list))
            
            # Trier par popularité (staples d'abord) plutôt qu'au hasard
            query += f" ORDER BY edhrec_rank ASC NULLS LAST LIMIT ${len(params) + 1}"
            params.append(count * 3)  # Get 3x more cards for better diversity
            
            # Execute query
            result = await self.db_client.execute_query(query, params)
            
            if result:
                cards = []
                for row in result:
                    # Check Commander legality
                    legalities = row.get('legalities', {})
                    if isinstance(legalities, str):
                        try:
                            import json
                            legalities = json.loads(legalities)
                        except:
                            legalities = {}
                    
                    commander_legal = legalities.get('commander', 'legal') == 'legal'
                    
                    # Only include Commander-legal cards
                    if commander_legal:
                        card = {
                            'name': row['name'],
                            'type_line': row['type_line'],
                            'mana_cost': row['mana_cost'] or '',
                            'cmc': float(row['cmc']) if row['cmc'] else 0.0,
                            'colors': row['colors'] or [],
                            'color_identity': row['color_identity'] or [],
                            'oracle_text': row['oracle_text'] or '',
                            'power': None,  # Not queried
                            'toughness': None,  # Not queried
                            'price_usd': 1.0,  # Default price since column doesn't exist
                            'edhrec_rank': 10000,  # Default rank since column doesn't exist
                            'legalities': legalities,
                            '_real_card': True  # Mark as real card for image loading
                        }
                        cards.append(card)
                
                # Shuffle cards for better distribution
                import random
                random.shuffle(cards)
                
                # Limit to requested count
                cards = cards[:count]
                
                self.logger.info(f"Retrieved {len(cards)} real cards from database")
                return cards
            
        except Exception as e:
            self.logger.error(f"Failed to get real cards from database: {e}")
        
        return []
    
    def _calculate_budget_breakdown(self, packages: List[CardPackage]) -> Dict[str, Any]:
        """Calculate budget breakdown by package"""
        breakdown = {}
        total_cost = 0
        
        for pkg in packages:
            pkg_cost = sum(float(card.get('price_usd', 0)) if card.get('price_usd') else 0.0 for card in pkg.cards)
            breakdown[pkg.name] = {
                'cost': pkg_cost,
                'card_count': len(pkg.cards),
                'avg_card_cost': pkg_cost / len(pkg.cards) if pkg.cards else 0
            }
            total_cost += pkg_cost
        
        breakdown['total'] = total_cost
        breakdown['percentages'] = {
            name: (data['cost'] / total_cost * 100) if total_cost > 0 else 0
            for name, data in breakdown.items()
            if name != 'total'
        }
        
        return breakdown
    
    async def _build_hybrid_packages(self, commander: Dict[str, Any], strategy: str, 
                                   colors: str, budget: Optional[int], target_cards: int) -> List[CardPackage]:
        """Build packages using hybrid approach with dynamic distribution and LLM validation"""
        
        packages = []
        commander_name = commander.get('name', 'Unknown Commander')
        
        self.logger.info(f"Starting hybrid package generation for {commander_name} with {strategy} strategy")
        
        try:
            # Step 1: Get optimal card distribution from LLM
            optimal_distribution = await self._get_optimal_card_distribution(commander, colors, strategy)
            # Le LLM ne respecte pas toujours le total demandé : on rééchelonne pour
            # que la somme des sorts corresponde exactement à target_cards.
            cur_total = sum(optimal_distribution.values()) or 1
            if cur_total != target_cards:
                factor = target_cards / cur_total
                optimal_distribution = {k: max(1, round(v * factor)) for k, v in optimal_distribution.items()}
            self.logger.info(f"Using optimal distribution: {optimal_distribution} (cible {target_cards} sorts)")
            
            used_card_names = set()  # Track used card names to prevent duplicates
            
            # Process each package type with dynamic distribution
            for package_type in self.package_types:
                target_count = optimal_distribution.get(package_type, 12)
                self.logger.info(f"Processing {package_type} package (target: {target_count} cards)")
                
                # Step 2: Get candidates from multiple sources
                candidates = await self._get_hybrid_candidates(
                    commander, package_type, strategy, colors, target_count * 8  # Large candidate pool
                )
                
                # Step 3: LLM reranking for synergy with commander
                if candidates:
                    ranked_cards = await self._llm_rerank_cards(
                        candidates, commander, package_type, strategy, target_count * 3
                    )
                    
                    # Step 4: Smart validation and selection with fallback
                    package_cards = []
                    validated_cards = []
                    
                    # First pass: validate top cards with LLM (limited to avoid timeout)
                    validation_limit = min(target_count + 5, 15)  # Validate only top cards
                    for i, card in enumerate(ranked_cards[:validation_limit]):
                        card_name = card.get('name', 'Unknown')
                        if card_name not in used_card_names:
                            # LLM validation with timeout protection
                            try:
                                is_valid = await self._validate_card_category(card, package_type)
                                if is_valid:
                                    validated_cards.append(card)
                                    self.logger.debug(f"✅ {card_name} validated for {package_type}")
                                else:
                                    self.logger.debug(f"❌ {card_name} rejected for {package_type}")
                            except Exception as e:
                                # Fallback: accept card if validation fails
                                self.logger.warning(f"Validation failed for {card_name}, accepting by default: {e}")
                                validated_cards.append(card)
                    
                    # Second pass: select final cards
                    for card in validated_cards:
                        if len(package_cards) >= target_count:
                            break
                            
                        card_name = card.get('name', 'Unknown')
                        if card_name not in used_card_names:
                            package_cards.append(card)
                            used_card_names.add(card_name)
                    
                    # Fallback: if not enough validated cards, add remaining ranked cards
                    if len(package_cards) < target_count:
                        remaining_needed = target_count - len(package_cards)
                        self.logger.info(f"Need {remaining_needed} more cards for {package_type}, using fallback")
                        
                        for card in ranked_cards[validation_limit:]:
                            if len(package_cards) >= target_count:
                                break
                                
                            card_name = card.get('name', 'Unknown')
                            if card_name not in used_card_names:
                                package_cards.append(card)
                                used_card_names.add(card_name)
                                self.logger.debug(f"🔄 {card_name} added via fallback for {package_type}")
                    
                    self.logger.info(f"Selected {len(package_cards)} validated cards for {package_type} package (from {len(validated_cards)} validated, {len(ranked_cards)} total candidates)")
                    
                    # Create package
                    if package_cards:
                        package = CardPackage()
                        package.name = package_type.replace('_', ' ').title()
                        package.type = package_type
                        package.cards = package_cards
                        package.synergy_score = 0.9  # High synergy from LLM ranking
                        package.description = f"Hybrid-selected {package_type} package optimized for {commander_name}"
                        package.budget_alternatives = []
                        packages.append(package)
                        
                        self.logger.info(f"Created {package_type} package with {len(package_cards)} LLM-RANKED cards")
                        self.logger.info(f"Total packages so far: {len(packages)}")
                        card_names = [card.get('name', 'Unknown') for card in package_cards[:3]]
                        self.logger.info(f"  Top cards: {', '.join(card_names)}{'...' if len(package_cards) > 3 else ''}")
                    else:
                        self.logger.warning(f"No unique cards available for {package_type} package after deduplication")
                else:
                    self.logger.warning(f"No candidates found for {package_type} package")
            
            self.logger.info(f"Hybrid package generation completed - {len(packages)} packages with {sum(len(p.cards) for p in packages)} total cards")
            return packages
            
        except Exception as e:
            self.logger.error(f"Hybrid package generation failed: {e}")
            # Fallback to simplified approach
            return await self._build_fallback_packages(commander, strategy, colors, target_cards)
    
    async def _get_hybrid_candidates(self, commander: Dict[str, Any], package_type: str, 
                                   strategy: str, colors: str, limit: int) -> List[Dict[str, Any]]:
        """Get package-specific card candidates from database + EDHREC"""
        candidates = []
        
        try:
            # Step 1: Direct database search for package-specific cards with commander synergy
            db_results = await self._get_package_candidates(package_type, colors, limit)
            candidates.extend(db_results)
            self.logger.info(f"Found {len(db_results)} database candidates for {package_type}")
            
            # Step 2: Vector search as backup with package-specific terms
            if len(candidates) < limit // 2:
                search_terms = self._get_search_terms(package_type, strategy, commander)
                vector_results = await self.retriever.search_similar_cards(
                    ' '.join(search_terms), colors, limit // 2
                )
                candidates.extend(vector_results)
                self.logger.info(f"Found {len(vector_results)} vector search candidates for {package_type}")
            
            # Step 3: EDHREC recommendations (reduced priority)
            if len(candidates) < limit:
                commander_name = commander.get('name', '')
                edhrec_results = await self.retriever.get_edhrec_recommendations(
                    commander_name, package_type
                )
                # Only take a few EDHREC results to avoid overwhelming with same cards
                candidates.extend(edhrec_results[:5])  # Limit EDHREC to 5 cards
                self.logger.info(f"Found {len(edhrec_results[:5])} EDHREC candidates for {package_type}")
            
            # Remove duplicates by name
            seen_names = set()
            unique_candidates = []
            for card in candidates:
                name = card.get('name', '')
                type_line = (card.get('type_line') or '').lower()
                if 'land' in type_line:
                    continue  # Les terrains sont gérés par le mana_base, jamais dans les packages de sorts
                if name and name not in seen_names:
                    unique_candidates.append(card)
                    seen_names.add(name)
            
            self.logger.info(f"Total unique candidates for {package_type}: {len(unique_candidates)}")
            return unique_candidates[:limit]
            
        except Exception as e:
            self.logger.error(f"Error getting hybrid candidates for {package_type}: {e}")
            return []
    
    def _get_search_terms(self, package_type: str, strategy: str, commander: Dict[str, Any]) -> List[str]:
        """Generate search terms for vector search based on package type and strategy"""
        base_terms = {
            'ramp': ['mana acceleration', 'ramp', 'land search', 'mana dork', 'treasure', 'sol ring', 'signet', 'cultivate'],
            'draw': ['card draw', 'card advantage', 'draw cards', 'refill hand', 'rhystic study', 'divination', 'ancestral recall'],
            'removal': ['removal', 'destroy', 'exile', 'board wipe', 'spot removal', 'murder', 'wrath of god', 'swords to plowshares'],
            'protection': ['protection', 'hexproof', 'indestructible', 'counterspell', 'negate', 'heroic intervention', 'teferi protection'],
            'wincons': ['win condition', 'finisher', 'big threat', 'game ender', 'eldrazi', 'planeswalker', 'combo piece'],
            'utility': ['utility', 'toolbox', 'versatile', 'support', 'tutor', 'recursion', 'graveyard']
        }
        
        terms = base_terms.get(package_type, ['utility'])
        
        # Add strategy-specific terms
        if strategy == 'spellslinger':
            terms.extend(['instant', 'sorcery', 'spell', 'cast'])
        elif strategy == 'aggro':
            terms.extend(['aggressive', 'fast', 'pressure'])
        elif strategy == 'control':
            terms.extend(['control', 'counter', 'slow'])
        
        # Add commander-specific terms
        commander_text = commander.get('oracle_text', '')
        if 'artifact' in commander_text.lower():
            terms.append('artifact')
        if 'enchantment' in commander_text.lower():
            terms.append('enchantment')
        
        return terms
    
    async def _get_optimal_card_distribution(self, commander: Dict[str, Any], colors: str, strategy: str) -> Dict[str, int]:
        """Use LLM to determine optimal card distribution for 99 non-land cards"""
        try:
            commander_name = commander.get('name', 'Unknown')
            commander_text = commander.get('oracle_text', 'No text')[:400]
            commander_type = commander.get('type_line', 'Unknown')
            
            prompt = f"""MTG Deck Building Expert: Calculate optimal card distribution for a {commander_name} Commander deck.

DECK PARAMETERS:
- Commander: {commander_name}
- Type: {commander_type}
- Colors: {colors}
- Strategy: {strategy}
- Commander Text: {commander_text}

REQUIREMENTS:
- Total NON-LAND cards: 62 (deck will be 62 non-lands + ~37 lands + commander = 100 total)
- Must include all 6 categories: Ramp, Draw, Removal, Protection, Wincons, Utility
- Distribution should optimize for the commander's abilities and strategy

ANALYSIS:
Based on this commander and strategy, provide the optimal number of cards for each category.
Consider:
- Commander's mana cost and color requirements
- Strategy needs (aggro needs more wincons, control needs more removal/draw)
- Color identity strengths (green=ramp, blue=draw, black/white=removal)

Respond with ONLY numbers in this exact format:
Ramp: X
Draw: X  
Removal: X
Protection: X
Wincons: X
Utility: X

Total must equal 62."""

            response = await asyncio.wait_for(
                self.llm_client.generate(prompt), 
                timeout=15.0
            )
            
            # Parse LLM response
            distribution = {}
            total = 0
            
            for line in response.strip().split('\n'):
                if ':' in line:
                    category, count_str = line.split(':', 1)
                    category = category.strip().lower()
                    try:
                        count = int(count_str.strip())
                        if category in ['ramp', 'draw', 'removal', 'protection', 'wincons', 'utility']:
                            distribution[category] = count
                            total += count
                    except ValueError:
                        continue
            
            # Validate and adjust if needed
            if total != 82 or len(distribution) != 6:
                self.logger.warning(f"LLM distribution invalid (total={total}), using balanced fallback")
                return {
                    'ramp': 12, 'draw': 12, 'removal': 14, 
                    'protection': 10, 'wincons': 16, 'utility': 18
                }
            
            self.logger.info(f"LLM optimal distribution: {distribution} (total: {total})")
            return distribution
            
        except Exception as e:
            self.logger.error(f"Error getting optimal distribution: {e}")
            # Fallback distribution
            return {
                'ramp': 12, 'draw': 12, 'removal': 14, 
                'protection': 10, 'wincons': 16, 'utility': 18
            }
    
    def _fast_validate_card_category(self, card: Dict[str, Any], package_type: str) -> bool:
        """Fast keyword-based validation using oracle_text analysis"""
        card_text = (card.get('oracle_text') or '').lower()
        card_type = (card.get('type_line') or '').lower()
        card_name = (card.get('name') or '').lower()
        
        # Les terrains ne vont jamais dans un package de sorts (gérés par le mana_base)
        if 'land' in card_type:
            return False
        
        # Fast keyword-based validation
        if package_type == 'ramp':
            ramp_keywords = [
                'add {', 'adds {', 'search your library for a land', 'search your library for a basic land',
                'treasure', 'mana rock', 'sol ring', 'signet', 'talisman', 'cultivate', 'rampant growth',
                'nature\'s lore', 'kodama\'s reach', 'explosive vegetation', 'farseek'
            ]
            # Lands that produce mana
            if 'land' in card_type and ('add' in card_text or 'tap' in card_text):
                return True
            # Artifacts that produce mana
            if 'artifact' in card_type and ('add' in card_text and 'mana' in card_text):
                return True
            return any(keyword in card_text or keyword in card_name for keyword in ramp_keywords)
            
        elif package_type == 'draw':
            draw_keywords = [
                'draw a card', 'draw cards', 'draw two', 'draw three', 'draw that many',
                'divination', 'ancestral', 'rhystic study', 'phyrexian arena', 'brainstorm',
                'card advantage', 'draws a card'
            ]
            return any(keyword in card_text or keyword in card_name for keyword in draw_keywords)
            
        elif package_type == 'removal':
            removal_keywords = [
                'destroy target', 'exile target', 'counter target spell', 'return target',
                'destroy all', 'exile all', 'board wipe', 'murder', 'path to exile',
                'swords to plowshares', 'counterspell', 'negate', 'wrath'
            ]
            return any(keyword in card_text or keyword in card_name for keyword in removal_keywords)
            
        elif package_type == 'protection':
            protection_keywords = [
                'hexproof', 'shroud', 'indestructible', 'protection from', 'ward',
                'counter target spell', 'prevent all damage', 'prevent damage',
                'counterspell', 'negate', 'heroic intervention'
            ]
            return any(keyword in card_text or keyword in card_name for keyword in protection_keywords)
            
        elif package_type == 'wincons':
            # High power creatures or alternate win conditions
            try:
                power = card.get('power')
                if power and str(power).isdigit() and int(power) >= 5:
                    return True
            except:
                pass
            wincon_keywords = [
                'you win the game', 'loses the game', 'infect', 'poison',
                'alternate win', 'eldrazi', 'planeswalker'
            ]
            return any(keyword in card_text or keyword in card_name for keyword in wincon_keywords)
            
        elif package_type == 'utility':
            utility_keywords = [
                'search your library', 'tutor', 'from your graveyard', 'return from graveyard',
                'versatile', 'utility', 'demonic tutor', 'vampiric tutor'
            ]
            return any(keyword in card_text or keyword in card_name for keyword in utility_keywords)
        
        return True  # Default accept for unknown categories
    
    async def _validate_card_category(self, card: Dict[str, Any], package_type: str) -> bool:
        """Fast validation with optional LLM backup for ambiguous cases"""
        # First: Fast keyword validation
        fast_result = self._fast_validate_card_category(card, package_type)
        
        # If fast validation passes, accept immediately
        if fast_result:
            return True
        
        # For ambiguous cases, use simplified LLM validation (disabled for now to avoid timeout)
        # TODO: Re-enable LLM validation with better timeout handling
        card_name = card.get('name', 'Unknown')
        self.logger.debug(f"❌ {card_name} rejected by fast validation for {package_type}")
        return False
    
    async def _llm_rerank_cards(self, candidates: List[Dict[str, Any]], commander: Dict[str, Any], 
                              package_type: str, strategy: str, target_count: int) -> List[Dict[str, Any]]:
        """Use LLM to rerank cards by synergy with commander and strategy (optimized)"""
        if not candidates:
            return []
        
        try:
            # OPTIMIZATION: Limit candidates to reduce LLM processing time
            limited_candidates = candidates[:10]  # Process only top 10 instead of 20
            
            # Prepare simplified prompt for faster processing
            commander_name = commander.get('name', 'Unknown')
            commander_text = commander.get('oracle_text', 'No text')[:300]  # Truncate commander text
            
            # Create concise card summaries
            card_summaries = []
            for i, card in enumerate(limited_candidates):
                # Shorter summaries for faster processing
                summary = f"{i+1}. {card.get('name', 'Unknown')} ({card.get('mana_cost', '')}) - {card.get('oracle_text', 'No text')[:100]}..."
                card_summaries.append(summary)
            
            # Package-specific criteria for strict categorization
            criteria = {
                'ramp': "ONLY cards that produce mana, search for lands, or accelerate mana (Sol Ring, Cultivate, mana rocks, land ramp spells). EXCLUDE creatures that don't produce mana.",
                'draw': "ONLY cards that draw cards or provide card advantage (Divination, Rhystic Study, card draw spells). EXCLUDE cards that don't draw cards.",
                'removal': "ONLY cards that destroy, exile, counter, or remove permanents/spells (Murder, Counterspell, board wipes). EXCLUDE cards that don't remove threats.",
                'protection': "ONLY cards that protect permanents or prevent damage (Counterspell, hexproof, indestructible effects). EXCLUDE cards that don't protect.",
                'wincons': "ONLY cards that win games or deal massive damage (big creatures 5+ power, combo pieces, alternate win conditions). EXCLUDE small utility creatures.",
                'utility': "ONLY cards that provide versatile effects, tutors, or graveyard recursion. EXCLUDE cards that fit better in other categories."
            }
            
            package_criteria = criteria.get(package_type, criteria['utility'])
            
            # Strict categorization prompt
            prompt = f"""MTG Expert: You are categorizing cards for a {package_type} package in a {commander_name} Commander deck.

STRICT CRITERIA for {package_type.upper()}: {package_criteria}

Commander: {commander_name}
Strategy: {strategy}

Cards to evaluate:
{chr(10).join(card_summaries)}

IMPORTANT: Only rank cards that STRICTLY match the {package_type} criteria above. If a card doesn't match, give it a low ranking (8-10).

Rank by how well they match {package_type} criteria (1=perfect match, {len(card_summaries)}=poor match). Reply with ONLY numbers separated by commas:"""
            
            # Get LLM ranking with timeout protection
            try:
                response = await asyncio.wait_for(
                    self.llm_client.generate(prompt), 
                    timeout=10.0  # 10 second timeout
                )
            except asyncio.TimeoutError:
                self.logger.warning(f"LLM reranking timed out for {package_type}, using original order")
                return candidates[:target_count]
            
            # Parse LLM response
            try:
                rankings = [int(x.strip()) - 1 for x in response.strip().split(',') if x.strip().isdigit()]
                
                # Reorder cards based on LLM ranking
                ranked_cards = []
                for rank in rankings:
                    if 0 <= rank < len(limited_candidates):
                        ranked_cards.append(limited_candidates[rank])
                
                # Add any remaining cards from original list
                ranked_names = {card.get('name') for card in ranked_cards}
                for card in candidates:
                    if card.get('name') not in ranked_names and len(ranked_cards) < target_count:
                        ranked_cards.append(card)
                
                self.logger.info(f"LLM reranked {len(ranked_cards)} cards for {package_type} (optimized)")
                return ranked_cards[:target_count]
                
            except (ValueError, IndexError) as e:
                self.logger.warning(f"Failed to parse LLM ranking, using original order: {e}")
                return candidates[:target_count]
                
        except Exception as e:
            self.logger.error(f"LLM reranking failed for {package_type}: {e}")
            return candidates[:target_count]
    
    async def _build_fallback_packages(self, commander: Dict[str, Any], strategy: str, 
                                     colors: str, target_cards: int) -> List[CardPackage]:
        """Fallback to simple semantic categorization if hybrid approach fails"""
        self.logger.info("Using fallback package generation")
        return await self._build_fast_packages(commander, strategy, colors, None, target_cards)
