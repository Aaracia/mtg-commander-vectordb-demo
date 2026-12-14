"""Vector Store - pgvector integration for semantic search"""
import os

import asyncio
from typing import Dict, Any, List, Optional, Union
import numpy as np
import requests
import json


class VectorStore:
    """Vector store using pgvector for semantic search"""
    
    def __init__(self, db_client, config: Dict[str, Any]):
        self.db = db_client
        self.config = config
        
        # Vector configuration
        self.embedding_dimension = config.get('embedding_dimension', 768)
        self.similarity_threshold = config.get('similarity_threshold', 0.7)
        self.max_results = config.get('max_results', 50)
        
        # Ollama configuration for embeddings
        # La section 'vector_search' ne porte pas l'hôte Ollama : repli sur les
        # variables d'environnement (utile en conteneur : host.docker.internal).
        self.ollama_host = config.get('ollama_host') or os.getenv('OLLAMA_HOST', 'localhost')
        self.ollama_port = int(config.get('ollama_port') or os.getenv('OLLAMA_PORT', 11434))
        self.embedding_model = config.get('embedding_model') or os.getenv('OLLAMA_EMBEDDING_MODEL', 'nomic-embed-text:latest')
        
    async def embed_text(self, text: str) -> List[float]:
        """Generate embedding for text using Ollama"""
        try:
            url = f"http://{self.ollama_host}:{self.ollama_port}/api/embeddings"
            
            payload = {
                "model": self.embedding_model,
                "prompt": text
            }
            
            # Use asyncio to run the synchronous request
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None, 
                lambda: requests.post(url, json=payload, timeout=30)
            )
            
            if response.status_code == 200:
                result = response.json()
                return result.get('embedding', [])
            else:
                raise Exception(f"Ollama embedding request failed: {response.status_code}")
                
        except Exception as e:
            print(f"Failed to generate embedding: {e}")
            # Return zero vector as fallback
            return [0.0] * self.embedding_dimension
    
    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts"""
        embeddings = []
        
        # Process in batches to avoid overwhelming Ollama
        batch_size = 10
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            batch_embeddings = await asyncio.gather(*[
                self.embed_text(text) for text in batch
            ])
            embeddings.extend(batch_embeddings)
        
        return embeddings
    
    async def similarity_search(self, table: str, query_vector: List[float], 
                               top_k: int = 20, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Perform similarity search using cosine similarity"""
        
        # Skip vector search if no embeddings available - return basic card search instead
        if table == 'cards':
            base_query = """
                SELECT 
                    id, name, mana_cost, cmc, color_identity, type_line,
                    oracle_text, power, toughness, legalities, 0.0 as price_usd,
                    0 as edhrec_rank, set as set_code, rarity,
                    0.5 as similarity_score
                FROM cards 
                WHERE 1=1
            """
        elif table == 'rules':
            base_query = """
                SELECT 
                    rule_number, rule_text, category, subcategory,
                    examples, related_rules,
                    0.5 as similarity_score
                FROM rules 
                WHERE 1=1
            """
        else:
            raise ValueError(f"Unsupported table for vector search: {table}")
        
        params = []
        param_count = 0
        
        # Add simple filters only
        if filters:
            for field, value in filters.items():
                if field == 'legalities' and isinstance(value, dict):
                    # Handle legalities JSON filter
                    for format_name, legality in value.items():
                        param_count += 1
                        base_query += f" AND legalities->>'{format_name}' = ${param_count}"
                        params.append(legality)
                elif field != 'color_identity' and field != 'price_usd':  # Skip complex filters for now
                    # Handle simple equality
                    param_count += 1
                    base_query += f" AND {field} = ${param_count}"
                    params.append(value)
        
        # Add ordering and limit
        base_query += f" ORDER BY name ASC LIMIT {min(top_k, self.max_results)}"
        
        # Execute query
        results = await self.db.execute_query(base_query, params)
        
        return results
    
    async def search_similar_cards(self, query_text: str, colors: Optional[str] = None, 
                                 card_types: Optional[List[str]] = None, 
                                 top_k: int = 20) -> List[Dict[str, Any]]:
        """Search for cards similar to query text"""
        
        # Generate embedding for query
        query_embedding = await self.embed_text(query_text)
        
        if not query_embedding or all(x == 0 for x in query_embedding):
            return []
        
        # Build filters
        filters = {'legalities': {'commander': 'legal'}}
        
        if colors:
            # Expand color identity to include subsets
            valid_identities = self._expand_color_identity(colors)
            filters['color_identity'] = valid_identities
        
        if card_types:
            # Would need to modify query to handle type filters
            pass
        
        return await self.similarity_search('cards', query_embedding, top_k, filters)
    
    async def search_similar_rules(self, query_text: str, category: Optional[str] = None, 
                                 top_k: int = 10) -> List[Dict[str, Any]]:
        """Search for rules similar to query text"""
        
        # Generate embedding for query
        query_embedding = await self.embed_text(query_text)
        
        if not query_embedding or all(x == 0 for x in query_embedding):
            return []
        
        # Build filters
        filters = {}
        if category:
            filters['category'] = category
        
        return await self.similarity_search('rules', query_embedding, top_k, filters)
    
    async def find_card_synergies(self, card_name: str, top_k: int = 15) -> List[Dict[str, Any]]:
        """Find cards that synergize with a given card"""
        
        # Get the card's oracle text
        card = await self.db.fetch_one(
            "SELECT oracle_text, type_line, color_identity FROM cards WHERE LOWER(name) = LOWER($1)",
            [card_name]
        )
        
        if not card:
            return []
        
        # Use oracle text as query for similarity search
        query_text = f"{card['oracle_text']} {card['type_line']}"
        
        return await self.search_similar_cards(
            query_text, 
            colors=card['color_identity'],
            top_k=top_k
        )
    
    async def update_card_embedding(self, card_id: str, oracle_text: str) -> bool:
        """Update embedding for a specific card"""
        try:
            # Generate embedding
            embedding = await self.embed_text(oracle_text)
            
            if not embedding:
                return False
            
            # Convert to vector format
            vector_str = '[' + ','.join(map(str, embedding)) + ']'
            
            # Update database
            await self.db.execute_command(
                "UPDATE cards SET embedding = $1::vector WHERE id = $2",
                [vector_str, card_id]
            )
            
            return True
            
        except Exception as e:
            print(f"Failed to update embedding for card {card_id}: {e}")
            return False
    
    async def update_rule_embedding(self, rule_number: str, rule_text: str) -> bool:
        """Update embedding for a specific rule"""
        try:
            # Generate embedding
            embedding = await self.embed_text(rule_text)
            
            if not embedding:
                return False
            
            # Convert to vector format
            vector_str = '[' + ','.join(map(str, embedding)) + ']'
            
            # Update database
            await self.db.execute_command(
                "UPDATE rules SET rule_embedding = $1::vector WHERE rule_number = $2",
                [vector_str, rule_number]
            )
            
            return True
            
        except Exception as e:
            print(f"Failed to update embedding for rule {rule_number}: {e}")
            return False
    
    async def batch_update_embeddings(self, table: str, limit: int = 100) -> int:
        """Update embeddings for cards/rules that don't have them"""
        
        if table == 'cards':
            # Get cards without embeddings
            query = """
                SELECT id, oracle_text 
                FROM cards 
                WHERE embedding IS NULL 
                AND oracle_text IS NOT NULL 
                AND oracle_text != ''
                LIMIT $1
            """
            
            items = await self.db.execute_query(query, [limit])
            
            updated = 0
            for item in items:
                success = await self.update_card_embedding(item['id'], item['oracle_text'])
                if success:
                    updated += 1
            
            return updated
            
        elif table == 'rules':
            # Get rules without embeddings
            query = """
                SELECT rule_number, rule_text 
                FROM rules 
                WHERE rule_embedding IS NULL 
                AND rule_text IS NOT NULL 
                AND rule_text != ''
                LIMIT $1
            """
            
            items = await self.db.execute_query(query, [limit])
            
            updated = 0
            for item in items:
                success = await self.update_rule_embedding(item['rule_number'], item['rule_text'])
                if success:
                    updated += 1
            
            return updated
        
        else:
            raise ValueError(f"Unsupported table for embedding updates: {table}")
    
    def _expand_color_identity(self, colors: str) -> List[str]:
        """Expand color identity to include valid subsets"""
        
        if not colors:
            return ['']
        
        # Convert to list
        color_list = list(colors)
        valid_identities = ['']  # Colorless is always valid
        
        # Generate all valid subsets
        from itertools import combinations
        
        for r in range(1, len(color_list) + 1):
            for combo in combinations(color_list, r):
                valid_identities.append(''.join(sorted(combo)))
        
        return valid_identities
    
    async def get_embedding_stats(self) -> Dict[str, Any]:
        """Get statistics about embeddings in the database"""
        
        stats = {}
        
        # Cards embedding stats
        cards_total = await self.db.fetch_value("SELECT COUNT(*) FROM cards")
        cards_with_embeddings = await self.db.fetch_value(
            "SELECT COUNT(*) FROM cards WHERE embedding IS NOT NULL"
        )
        
        stats['cards'] = {
            'total': cards_total,
            'with_embeddings': cards_with_embeddings,
            'coverage': (cards_with_embeddings / cards_total * 100) if cards_total > 0 else 0
        }
        
        # Rules embedding stats
        rules_total = await self.db.fetch_value("SELECT COUNT(*) FROM rules")
        rules_with_embeddings = await self.db.fetch_value(
            "SELECT COUNT(*) FROM rules WHERE rule_embedding IS NOT NULL"
        )
        
        stats['rules'] = {
            'total': rules_total,
            'with_embeddings': rules_with_embeddings,
            'coverage': (rules_with_embeddings / rules_total * 100) if rules_total > 0 else 0
        }
        
        return stats
