"""Mana Base Agent - Optimizes mana base for consistency and efficiency"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass
import asyncio

from utils.types import Agent, Message, State, Result
from db.queries import CardQueries
from .calculator import ManaBaseCalculator


class ManaBaseAgent(Agent):
    """Agent responsible for mana base optimization"""
    
    def __init__(self, config: Dict[str, Any], db_client, llm_client, logger):
        super().__init__(config, db_client, llm_client, logger)
        self.card_queries = CardQueries(db_client)
        self.calculator = ManaBaseCalculator(config, logger)
        
        # Configuration
        self.calculation_method = config.get('calculation_method', 'hypergeometric')
        self.target_consistency = config.get('target_consistency', 0.9)
        self.budget_tiers = config.get('budget_tiers', {
            'budget': 50, 'mid': 150, 'optimal': 500
        })
        self.land_types = config.get('land_types', [
            'basics', 'duals', 'fetches', 'shocks', 'checks', 'fastlands', 'utility'
        ])
        
    async def run(self, input_msg: Message, context: State) -> Result:
        """Optimize mana base for the deck"""
        try:
            self.logger.info("Starting mana base optimization")
            
            # Extract deck information
            deck_info = self._extract_deck_info(context)
            
            if not deck_info['colors']:
                return Result.error("No color identity found for mana base optimization")
            
            # Analyze mana requirements
            mana_requirements = await self._analyze_mana_requirements(deck_info)
            
            # Calculate optimal mana base
            mana_base = await self._calculate_optimal_mana_base(deck_info, mana_requirements)
            
            # Generate budget alternatives
            budget_alternatives = await self._generate_budget_alternatives(mana_base, deck_info)
            
            # Provide recommendations and explanations
            recommendations = await self._generate_recommendations(mana_base, deck_info)
            
            result = {
                'recommended_lands': mana_base['lands'],
                'recommended_rocks': mana_base['rocks'],
                'mana_requirements': mana_requirements,
                'budget_alternatives': budget_alternatives,
                'recommendations': recommendations,
                'consistency_analysis': mana_base['consistency'],
                'total_mana_sources': len(mana_base['lands']) + len(mana_base['rocks'])
            }
            
            self.logger.info(f"Mana base optimization completed - {result['total_mana_sources']} mana sources")
            return Result.success(result)
            
        except Exception as e:
            self.logger.error(f"Mana base optimization failed: {e}")
            return Result.error(str(e))
    
    def _extract_deck_info(self, context: State) -> Dict[str, Any]:
        """Extract deck information from context"""
        
        # Get commander
        commander_data = context.get('commander_search', {})
        commander = None
        if commander_data.get('commanders'):
            commander = commander_data['commanders'][0]
        
        # Get all non-land cards
        nonland_cards = []
        
        # Cards from packages (excluding lands)
        packages = context.get('synergy_search', {}).get('packages', [])
        for package in packages:
            if isinstance(package, dict) and 'cards' in package:
                for card in package['cards']:
                    if 'Land' not in card.get('type_line', ''):
                        nonland_cards.append(card)
        
        # Get existing mana rocks from packages
        existing_rocks = []
        for package in packages:
            if isinstance(package, dict) and 'cards' in package:
                for card in package['cards']:
                    if self._is_mana_rock(card):
                        existing_rocks.append(card)
        
        return {
            'commander': commander,
            'nonland_cards': nonland_cards,
            'existing_rocks': existing_rocks,
            'colors': context.get('colors', ''),
            'strategy': context.get('strategy', 'unknown'),
            'budget': context.get('budget'),
            'power_level': context.get('power_level', 7)
        }
    
    async def _analyze_mana_requirements(self, deck_info: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze mana requirements for the deck"""
        
        colors = deck_info['colors']
        nonland_cards = deck_info['nonland_cards']
        commander = deck_info['commander']
        
        # Count color requirements
        color_requirements = self.calculator.analyze_color_requirements(
            nonland_cards, commander, colors
        )
        
        # Analyze mana curve
        curve_analysis = self.calculator.analyze_mana_curve(nonland_cards)
        
        # Calculate pip requirements
        pip_requirements = self.calculator.calculate_pip_requirements(
            nonland_cards, commander
        )
        
        return {
            'color_requirements': color_requirements,
            'curve_analysis': curve_analysis,
            'pip_requirements': pip_requirements,
            'total_nonland_cards': len(nonland_cards)
        }
    
    async def _calculate_optimal_mana_base(self, deck_info: Dict[str, Any], 
                                         mana_requirements: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate optimal mana base"""
        
        colors = deck_info['colors']
        budget = deck_info['budget']
        strategy = deck_info['strategy']
        
        # Determine budget tier
        budget_tier = self._determine_budget_tier(budget)
        
        # Calculate land count
        total_lands = self.calculator.calculate_optimal_land_count(
            len(deck_info['nonland_cards']), 
            mana_requirements['curve_analysis'],
            strategy
        )
        
        # Select lands
        lands = await self._select_lands(
            colors, total_lands, budget_tier, mana_requirements
        )
        
        # Select mana rocks
        rocks = await self._select_mana_rocks(
            colors, budget_tier, deck_info['existing_rocks'], strategy
        )
        
        # Calculate consistency
        consistency = self.calculator.calculate_consistency(
            lands, rocks, mana_requirements
        )
        
        return {
            'lands': lands,
            'rocks': rocks,
            'consistency': consistency,
            'budget_tier': budget_tier
        }
    
    async def _select_lands(self, colors: str, total_lands: int, budget_tier: str,
                          mana_requirements: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Select optimal lands for the mana base"""
        
        lands = []
        remaining_slots = total_lands
        
        # Basic lands first
        basic_count = max(1, total_lands // 4)  # At least 25% basics
        basics = await self._get_basic_lands(colors, basic_count)
        lands.extend(basics)
        remaining_slots -= len(basics)
        
        # Dual lands based on budget tier
        if budget_tier == 'optimal':
            duals = await self._get_premium_duals(colors, remaining_slots // 2)
        elif budget_tier == 'mid':
            duals = await self._get_mid_tier_duals(colors, remaining_slots // 2)
        else:
            duals = await self._get_budget_duals(colors, remaining_slots // 2)
        
        lands.extend(duals)
        remaining_slots -= len(duals)
        
        # Utility lands
        if remaining_slots > 0:
            utility = await self._get_utility_lands(colors, remaining_slots, budget_tier)
            lands.extend(utility)
        
        # Compléter avec des terrains de base si les requêtes de lands non-basiques
        # n'ont pas rempli la cible (les terrains de base sont illimités en Commander).
        if len(lands) < total_lands:
            extra = await self._get_basic_lands(colors, total_lands - len(lands))
            lands.extend(extra)
        
        return lands[:total_lands]
    
    async def _select_mana_rocks(self, colors: str, budget_tier: str,
                               existing_rocks: List[Dict[str, Any]], 
                               strategy: str) -> List[Dict[str, Any]]:
        """Select mana rocks for acceleration"""
        
        # Don't add rocks if we already have enough
        if len(existing_rocks) >= 8:
            return existing_rocks
        
        rocks = list(existing_rocks)
        target_rocks = 6 if strategy in ['ramp', 'combo'] else 4
        
        # Add essential rocks
        essential_rocks = await self._get_essential_rocks(colors, budget_tier)
        
        for rock in essential_rocks:
            if len(rocks) >= target_rocks:
                break
            if not any(r['name'] == rock['name'] for r in rocks):
                rocks.append(rock)
        
        return rocks
    
    async def _get_basic_lands(self, colors: str, count: int) -> List[Dict[str, Any]]:
        """Get basic lands for colors"""
        
        color_to_basic = {
            'W': 'Plains',
            'U': 'Island', 
            'B': 'Swamp',
            'R': 'Mountain',
            'G': 'Forest'
        }
        
        basics = []
        colors_list = list(colors)
        
        # Distribute basics evenly
        per_color = count // len(colors_list) if colors_list else 0
        remainder = count % len(colors_list) if colors_list else 0
        
        for i, color in enumerate(colors_list):
            basic_count = per_color + (1 if i < remainder else 0)
            basic_name = color_to_basic.get(color, 'Wastes')
            
            for _ in range(basic_count):
                basics.append({
                    'name': basic_name,
                    'type_line': 'Basic Land',
                    'color_identity': color,
                    'price_usd': 0.1
                })
        
        return basics
    
    async def _get_premium_duals(self, colors: str, count: int) -> List[Dict[str, Any]]:
        """Get premium dual lands (fetches, shocks, etc.)"""
        
        # This would query the database for actual cards
        # For now, return placeholder data
        duals = []
        
        if len(colors) >= 2:
            # Add fetch lands and shock lands
            premium_lands = [
                {'name': 'Scalding Tarn', 'colors': 'UR', 'price_usd': 25.0},
                {'name': 'Steam Vents', 'colors': 'UR', 'price_usd': 15.0},
                {'name': 'Command Tower', 'colors': colors, 'price_usd': 1.0}
            ]
            
            for land in premium_lands[:count]:
                if set(land['colors']).issubset(set(colors)):
                    duals.append({
                        'name': land['name'],
                        'type_line': 'Land',
                        'color_identity': land['colors'],
                        'price_usd': land['price_usd']
                    })
        
        return duals
    
    async def _get_mid_tier_duals(self, colors: str, count: int) -> List[Dict[str, Any]]:
        """Get mid-tier dual lands"""
        
        duals = []
        
        if len(colors) >= 2:
            mid_lands = [
                {'name': 'Command Tower', 'colors': colors, 'price_usd': 1.0},
                {'name': 'Exotic Orchard', 'colors': colors, 'price_usd': 2.0},
                {'name': 'City of Brass', 'colors': colors, 'price_usd': 8.0}
            ]
            
            for land in mid_lands[:count]:
                duals.append({
                    'name': land['name'],
                    'type_line': 'Land',
                    'color_identity': land['colors'],
                    'price_usd': land['price_usd']
                })
        
        return duals
    
    async def _get_budget_duals(self, colors: str, count: int) -> List[Dict[str, Any]]:
        """Get budget dual lands"""
        
        duals = []
        
        if len(colors) >= 2:
            budget_lands = [
                {'name': 'Command Tower', 'colors': colors, 'price_usd': 1.0},
                {'name': 'Terramorphic Expanse', 'colors': '', 'price_usd': 0.5},
                {'name': 'Evolving Wilds', 'colors': '', 'price_usd': 0.5}
            ]
            
            for land in budget_lands[:count]:
                duals.append({
                    'name': land['name'],
                    'type_line': 'Land',
                    'color_identity': land['colors'],
                    'price_usd': land['price_usd']
                })
        
        return duals
    
    async def _get_utility_lands(self, colors: str, count: int, budget_tier: str) -> List[Dict[str, Any]]:
        """Get utility lands"""
        
        utility_lands = []
        
        # Basic utility lands that fit most budgets
        utilities = [
            {'name': 'Reliquary Tower', 'colors': '', 'price_usd': 2.0},
            {'name': 'Rogue\'s Passage', 'colors': '', 'price_usd': 1.0}
        ]
        
        for land in utilities[:count]:
            utility_lands.append({
                'name': land['name'],
                'type_line': 'Land',
                'color_identity': land['colors'],
                'price_usd': land['price_usd']
            })
        
        return utility_lands
    
    async def _get_essential_rocks(self, colors: str, budget_tier: str) -> List[Dict[str, Any]]:
        """Get essential mana rocks"""
        
        rocks = []
        
        # Always include Sol Ring
        rocks.append({
            'name': 'Sol Ring',
            'type_line': 'Artifact',
            'cmc': 1,
            'color_identity': '',
            'price_usd': 1.0
        })
        
        # Add signets/talismans based on colors
        if len(colors) >= 2:
            rocks.append({
                'name': 'Arcane Signet',
                'type_line': 'Artifact',
                'cmc': 2,
                'color_identity': '',
                'price_usd': 1.0
            })
        
        # Budget-dependent rocks
        if budget_tier in ['mid', 'optimal']:
            rocks.append({
                'name': 'Mana Crypt',
                'type_line': 'Artifact',
                'cmc': 0,
                'color_identity': '',
                'price_usd': 150.0 if budget_tier == 'optimal' else 0
            })
        
        return rocks
    
    def _is_mana_rock(self, card: Dict[str, Any]) -> bool:
        """Check if a card is a mana rock"""
        
        oracle_text = card.get('oracle_text', '').lower()
        type_line = card.get('type_line', '').lower()
        
        return ('artifact' in type_line and 
                ('add' in oracle_text and 'mana' in oracle_text))
    
    def _determine_budget_tier(self, budget: Optional[int]) -> str:
        """Determine budget tier for mana base"""
        
        if not budget:
            return 'mid'
        
        if budget >= self.budget_tiers['optimal']:
            return 'optimal'
        elif budget >= self.budget_tiers['mid']:
            return 'mid'
        else:
            return 'budget'
    
    async def _generate_budget_alternatives(self, mana_base: Dict[str, Any], 
                                          deck_info: Dict[str, Any]) -> Dict[str, Any]:
        """Generate budget alternatives for expensive mana base cards"""
        
        alternatives = {}
        
        # Check each land for budget alternatives
        for land in mana_base['lands']:
            price = land.get('price_usd', 0)
            if price > 10:  # Expensive land
                # Find cheaper alternatives
                cheaper_options = await self._find_cheaper_land_alternatives(land, deck_info['colors'])
                if cheaper_options:
                    alternatives[land['name']] = cheaper_options
        
        # Check mana rocks
        for rock in mana_base['rocks']:
            price = rock.get('price_usd', 0)
            if price > 20:  # Expensive rock
                cheaper_options = await self._find_cheaper_rock_alternatives(rock)
                if cheaper_options:
                    alternatives[rock['name']] = cheaper_options
        
        return alternatives
    
    async def _find_cheaper_land_alternatives(self, land: Dict[str, Any], 
                                            colors: str) -> List[Dict[str, Any]]:
        """Find cheaper alternatives to expensive lands"""
        
        # Simplified - would use database queries in practice
        alternatives = [
            {
                'name': 'Command Tower',
                'type_line': 'Land',
                'color_identity': colors,
                'price_usd': 1.0,
                'note': 'Budget alternative that produces any color'
            }
        ]
        
        return alternatives
    
    async def _find_cheaper_rock_alternatives(self, rock: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Find cheaper alternatives to expensive mana rocks"""
        
        alternatives = [
            {
                'name': 'Mind Stone',
                'type_line': 'Artifact',
                'cmc': 2,
                'color_identity': '',
                'price_usd': 1.0,
                'note': 'Budget alternative with card draw'
            }
        ]
        
        return alternatives
    
    async def _generate_recommendations(self, mana_base: Dict[str, Any], 
                                      deck_info: Dict[str, Any]) -> List[str]:
        """Generate mana base recommendations"""
        
        recommendations = []
        
        total_sources = len(mana_base['lands']) + len(mana_base['rocks'])
        
        # Land count recommendations
        if len(mana_base['lands']) < 35:
            recommendations.append("Consider adding more lands for consistency")
        elif len(mana_base['lands']) > 40:
            recommendations.append("High land count - ensure you have enough spells")
        
        # Color fixing recommendations
        if len(deck_info['colors']) >= 3:
            fixing_lands = sum(1 for land in mana_base['lands'] 
                             if len(land.get('color_identity', '')) > 1)
            if fixing_lands < 5:
                recommendations.append("Add more color fixing for 3+ color deck")
        
        # Mana rock recommendations
        if len(mana_base['rocks']) < 3:
            recommendations.append("Consider adding more mana rocks for acceleration")
        
        # Strategy-specific recommendations
        strategy = deck_info['strategy']
        if strategy == 'aggro' and len(mana_base['rocks']) > 6:
            recommendations.append("Aggro decks typically need fewer mana rocks")
        elif strategy in ['combo', 'control'] and len(mana_base['rocks']) < 6:
            recommendations.append(f"{strategy.title()} decks benefit from more mana acceleration")
        
        return recommendations
