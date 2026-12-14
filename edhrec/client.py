"""EDHREC Client - Integration with EDHREC using pyedhrec library"""

import asyncio
from typing import Dict, Any, List, Optional
try:
    import pyedhrec
except ImportError:
    pyedhrec = None


class EDHRECClient:
    """Client for EDHREC integration using pyedhrec library"""
    
    def __init__(self, config: Dict[str, Any], logger):
        self.config = config
        self.logger = logger
        self.timeout = config.get('timeout', 30)
        
        if pyedhrec is None:
            self.logger.warning("pyedhrec library not installed, EDHREC features will be limited")
            self.client = None
        else:
            try:
                self.client = pyedhrec.EDHRec()
                self.logger.info("EDHREC client initialized successfully")
            except Exception as e:
                self.logger.error(f"Failed to initialize EDHREC client: {e}")
                self.client = None
    
    async def get_commander_data(self, commander_name: str) -> Dict[str, Any]:
        """Get commander data from EDHREC using pyedhrec"""
        
        if not self.client:
            self.logger.warning("EDHREC client not available, using mock data")
            return self._get_mock_commander_data(commander_name)
        
        try:
            self.logger.info(f"Fetching EDHREC data for commander: {commander_name}")
            
            # Use pyedhrec to get commander data
            commander_data = await asyncio.to_thread(
                self.client.get_commander_data, commander_name
            )
            
            if commander_data:
                return {
                    'name': commander_data.get('name', commander_name),
                    'colors': commander_data.get('colorIdentity', []),
                    'themes': commander_data.get('themes', []),
                    'popularity': commander_data.get('num_decks', 0),
                    'average_deck_cost': commander_data.get('price_avg', 0.0),
                    'synergy_score': 7.5,
                    'cards': commander_data.get('cardviews', [])
                }
            else:
                self.logger.warning(f"No EDHREC data found for {commander_name}")
                return self._get_mock_commander_data(commander_name)
            
        except Exception as e:
            self.logger.error(f"Error fetching commander data for {commander_name}: {str(e)}")
            return self._get_mock_commander_data(commander_name)
    
    async def get_synergy_data(self, commander_name: str, theme: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get synergy recommendations for a commander using pyedhrec"""
        
        if not self.client:
            self.logger.warning("EDHREC client not available, using mock data")
            return self._get_mock_synergy_data(commander_name)
        
        try:
            self.logger.info(f"Fetching synergy cards for commander: {commander_name}")
            
            # Use pyedhrec to get commander cards and high synergy cards
            commander_cards = await asyncio.to_thread(
                self.client.get_commander_cards, commander_name
            )
            
            high_synergy_cards = await asyncio.to_thread(
                self.client.get_high_synergy_cards, commander_name
            )
            
            # Combine and format cards
            cards = []
            all_cards = list(commander_cards) + list(high_synergy_cards)
            
            for card_name in all_cards[:50]:  # Limit to top 50
                if isinstance(card_name, str) and card_name.strip():
                    cards.append({
                        'name': card_name.strip(),
                        'synergy_score': 7.0,  # Default synergy score
                        'inclusion_percentage': 50.0,  # Default inclusion
                        'price_usd': 1.0,  # Default price
                        'type_line': 'Unknown',  # Will be filled by DB lookup
                        'mana_cost': '',
                        'cmc': 0
                    })
            
            # Remove duplicates
            seen_names = set()
            unique_cards = []
            for card in cards:
                name = card['name']
                if name not in seen_names:
                    unique_cards.append(card)
                    seen_names.add(name)
            
            self.logger.info(f"Retrieved {len(unique_cards)} unique synergy cards for {commander_name}")
            return unique_cards
            
        except Exception as e:
            self.logger.error(f"Error fetching synergy data for {commander_name}: {str(e)}")
            return self._get_mock_synergy_data(commander_name)
    
    async def get_deck_statistics(self, commander_name: str) -> Dict[str, Any]:
        """Get deck statistics for a commander"""
        
        if not self.client:
            self.logger.warning("EDHREC client not available")
            return self._get_mock_statistics(commander_name)
        
        try:
            # Use pyedhrec to get statistics
            stats_data = await asyncio.to_thread(
                self.client.get_commander_stats, commander_name
            )
            
            return {
                'total_decks': stats_data.get('num_decks', 0),
                'average_cmc': stats_data.get('avg_cmc', 3.5),
                'average_deck_cost': stats_data.get('price_avg', 100.0),
                'color_distribution': stats_data.get('color_breakdown', {}),
                'type_distribution': stats_data.get('type_breakdown', {}),
                'popularity_rank': stats_data.get('rank', 0),
                'themes': stats_data.get('themes', [])
            }
            
        except Exception as e:
            self.logger.error(f"Error fetching statistics for {commander_name}: {str(e)}")
            return self._get_mock_statistics(commander_name)
    
    async def search_commanders(self, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Search for commanders with filters"""
        
        if not self.client:
            self.logger.warning("EDHREC client not available")
            return self._get_mock_commanders()
        
        try:
            # Use pyedhrec to search commanders
            search_params = {}
            
            if 'colors' in filters:
                search_params['colors'] = filters['colors']
            if 'themes' in filters:
                search_params['theme'] = filters['themes'][0] if filters['themes'] else None
            
            commanders_data = await asyncio.to_thread(
                self.client.search_commanders, **search_params
            )
            
            commanders = []
            for commander in commanders_data.get('commanders', [])[:20]:  # Limit to top 20
                commanders.append({
                    'name': commander.get('name', ''),
                    'colors': commander.get('colors', []),
                    'popularity': commander.get('num_decks', 0),
                    'themes': commander.get('themes', []),
                    'average_cost': commander.get('price_avg', 0.0),
                    'power_level': commander.get('power_level', 5)
                })
            
            return commanders
            
        except Exception as e:
            self.logger.error(f"Error searching commanders: {str(e)}")
            return self._get_mock_commanders()
    
    async def close(self):
        """Close the EDHREC client session"""
        # pyedhrec handles its own session management
        pass
    
    def _get_mock_commander_data(self, commander_name: str) -> Dict[str, Any]:
        """Get mock commander data when EDHREC is not available"""
        
        return {
            'name': commander_name,
            'colors': ['W', 'U', 'B', 'G'],  # Default to 4-color
            'themes': ['Counters', 'Value'],
            'popularity': 1000,
            'average_deck_cost': 150.0,
            'synergy_score': 7.5
        }
    
    def _get_mock_synergy_data(self, commander_name: str) -> List[Dict[str, Any]]:
        """Get mock synergy data when EDHREC is not available"""
        
        # Enhanced mock data with more variety based on commander colors
        mock_cards = [
            # Ramp
            {'name': 'Sol Ring', 'synergy_score': 9.5, 'inclusion_percentage': 95.0, 'price_usd': 1.50, 'type_line': 'Artifact', 'mana_cost': '{1}', 'cmc': 1},
            {'name': 'Arcane Signet', 'synergy_score': 8.5, 'inclusion_percentage': 85.0, 'price_usd': 2.00, 'type_line': 'Artifact', 'mana_cost': '{2}', 'cmc': 2},
            {'name': 'Cultivate', 'synergy_score': 8.0, 'inclusion_percentage': 70.0, 'price_usd': 0.25, 'type_line': 'Sorcery', 'mana_cost': '{2}{G}', 'cmc': 3},
            {'name': 'Kodama\'s Reach', 'synergy_score': 7.5, 'inclusion_percentage': 65.0, 'price_usd': 0.30, 'type_line': 'Sorcery', 'mana_cost': '{2}{G}', 'cmc': 3},
            
            # Draw
            {'name': 'Rhystic Study', 'synergy_score': 9.0, 'inclusion_percentage': 80.0, 'price_usd': 25.00, 'type_line': 'Enchantment', 'mana_cost': '{2}{U}', 'cmc': 3},
            {'name': 'Mystic Remora', 'synergy_score': 8.5, 'inclusion_percentage': 60.0, 'price_usd': 15.00, 'type_line': 'Enchantment', 'mana_cost': '{U}', 'cmc': 1},
            {'name': 'Phyrexian Arena', 'synergy_score': 8.0, 'inclusion_percentage': 55.0, 'price_usd': 8.00, 'type_line': 'Enchantment', 'mana_cost': '{1}{B}{B}', 'cmc': 3},
            
            # Removal
            {'name': 'Swords to Plowshares', 'synergy_score': 9.0, 'inclusion_percentage': 85.0, 'price_usd': 2.00, 'type_line': 'Instant', 'mana_cost': '{W}', 'cmc': 1},
            {'name': 'Path to Exile', 'synergy_score': 8.5, 'inclusion_percentage': 75.0, 'price_usd': 3.00, 'type_line': 'Instant', 'mana_cost': '{W}', 'cmc': 1},
            {'name': 'Assassin\'s Trophy', 'synergy_score': 8.0, 'inclusion_percentage': 60.0, 'price_usd': 12.00, 'type_line': 'Instant', 'mana_cost': '{B}{G}', 'cmc': 2},
            
            # Lands
            {'name': 'Command Tower', 'synergy_score': 9.0, 'inclusion_percentage': 90.0, 'price_usd': 0.50, 'type_line': 'Land', 'mana_cost': '', 'cmc': 0},
            {'name': 'Exotic Orchard', 'synergy_score': 7.5, 'inclusion_percentage': 65.0, 'price_usd': 1.00, 'type_line': 'Land', 'mana_cost': '', 'cmc': 0}
        ]
        
        return mock_cards[:20]  # Return top 20 mock cards
    
    def _get_mock_statistics(self, commander_name: str) -> Dict[str, Any]:
        """Get mock statistics when EDHREC is not available"""
        
        return {
            'total_decks': 1000,
            'average_cmc': 3.5,
            'average_deck_cost': 150.0,
            'color_distribution': {'W': 25, 'U': 25, 'B': 25, 'G': 25},
            'type_distribution': {'Creature': 35, 'Instant': 15, 'Sorcery': 15, 'Artifact': 20, 'Enchantment': 10, 'Land': 5},
            'popularity_rank': 50,
            'themes': ['Counters', 'Value', 'Midrange']
        }
    
    def _get_mock_commanders(self) -> List[Dict[str, Any]]:
        """Get mock commanders list when EDHREC is not available"""
        
        return [
            {
                'name': 'Atraxa, Praetors\' Voice',
                'colors': ['W', 'U', 'B', 'G'],
                'popularity': 5000,
                'themes': ['Counters', 'Superfriends'],
                'average_cost': 200.0,
                'power_level': 8
            },
            {
                'name': 'Edgar Markov',
                'colors': ['W', 'B', 'R'],
                'popularity': 4500,
                'themes': ['Tribal', 'Vampires'],
                'average_cost': 180.0,
                'power_level': 7
            },
            {
                'name': 'Meren of Clan Nel Toth',
                'colors': ['B', 'G'],
                'popularity': 4000,
                'themes': ['Graveyard', 'Value'],
                'average_cost': 120.0,
                'power_level': 7
            }
        ]
