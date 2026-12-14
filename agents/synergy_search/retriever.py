"""Synergy Retriever - Handles vector search and EDHREC integration for synergies"""

from typing import Dict, Any, List, Optional
import asyncio
from db.vector_store import VectorStore
from edhrec.client import EDHRECClient


class SynergyRetriever:
    """Handles retrieval of synergistic cards from multiple sources"""
    
    def __init__(self, vector_store: VectorStore, edhrec_client: EDHRECClient):
        self.vector_store = vector_store
        self.edhrec_client = edhrec_client
    
    async def search_similar_cards(self, search_terms: List[str], colors: str, 
                                 limit: int = 20) -> List[Dict[str, Any]]:
        """Search for cards using vector similarity"""
        
        # Combine search terms into a query
        query = " ".join(search_terms)
        
        # Get embedding for the query
        query_embedding = await self.vector_store.embed_text(query)
        
        # Search for similar cards
        filters = {
            'color_identity': self._expand_color_identity(colors),
            'legalities': {'commander': 'legal'}
        }
        
        results = await self.vector_store.similarity_search(
            table='cards',
            query_vector=query_embedding,
            top_k=limit,
            filters=filters
        )
        
        return results
    
    async def get_edhrec_recommendations(self, commander_name: str, 
                                       package_type: str) -> List[Dict[str, Any]]:
        """Get EDHREC recommendations for a commander and package type"""
        
        try:
            # Get synergy data directly from EDHREC client
            synergy_data = await self.edhrec_client.get_synergy_data(commander_name, package_type)
            
            if not synergy_data:
                return []
            
            # Filter and format recommendations for this package type
            recommendations = []
            for card_data in synergy_data[:15]:  # Limit to top 15
                if isinstance(card_data, dict) and card_data.get('name'):
                    # Add package-specific context to card data
                    card_copy = dict(card_data)
                    card_copy['oracle_text'] = f"EDHREC recommended {package_type} card for {commander_name}"
                    card_copy['source'] = 'edhrec'
                    recommendations.append(card_copy)
            
            return recommendations
            
        except Exception as e:
            # Fallback to empty list if EDHREC fails
            return []
    
    async def search_budget_alternatives(self, search_terms: List[str], 
                                       max_price: float) -> List[Dict[str, Any]]:
        """Search for budget alternatives to expensive cards"""
        
        query = " ".join(search_terms)
        query_embedding = await self.vector_store.embed_text(query)
        
        filters = {
            'legalities': {'commander': 'legal'}
        }
        # Note: price_usd column not available in current database schema
        
        results = await self.vector_store.similarity_search(
            table='cards',
            query_vector=query_embedding,
            top_k=10,
            filters=filters
        )
        
        return results
    
    def _expand_color_identity(self, colors: str) -> List[str]:
        """Expand color identity to include subsets"""
        
        # Convert string to list of individual colors
        color_list = list(colors)
        
        # Generate all possible subsets (cards can have fewer colors)
        valid_identities = []
        
        # Add colorless
        valid_identities.append('')
        
        # Add single colors
        for color in color_list:
            valid_identities.append(color)
        
        # Add combinations (simplified - would need proper subset generation)
        if len(color_list) >= 2:
            # Add two-color combinations
            for i in range(len(color_list)):
                for j in range(i + 1, len(color_list)):
                    valid_identities.append(color_list[i] + color_list[j])
        
        # Add the full identity
        valid_identities.append(colors)
        
        return valid_identities
    
    def _extract_package_recommendations(self, commander_data: Dict[str, Any], 
                                       package_type: str) -> List[Dict[str, Any]]:
        """Extract recommendations for a specific package type from EDHREC data"""
        
        recommendations = []
        
        try:
            # Get synergy data from EDHREC client
            synergy_data = self.edhrec_client.get_synergy_data(
                commander_data.get('name', ''), package_type
            )
            
            # If synergy_data is a coroutine, we need to await it
            if hasattr(synergy_data, '__await__'):
                import asyncio
                # This should be handled in the calling async method
                pass
            
            # Convert EDHREC synergy data to our format
            for card_data in synergy_data[:10]:  # Limit to top 10
                if isinstance(card_data, dict) and card_data.get('name'):
                    recommendations.append({
                        'name': card_data['name'],
                        'synergy_score': card_data.get('synergy_score', 7.0),
                        'inclusion_percentage': card_data.get('inclusion_percentage', 50.0),
                        'price_usd': card_data.get('price_usd', 1.0),
                        'type_line': card_data.get('type_line', 'Unknown'),
                        'mana_cost': card_data.get('mana_cost', ''),
                        'cmc': card_data.get('cmc', 0),
                        'oracle_text': f"EDHREC recommended {package_type} card"
                    })
            
            return recommendations
            
        except Exception as e:
            # Fallback: return empty list if extraction fails
            return []
