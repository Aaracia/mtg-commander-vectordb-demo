"""Database Client - PostgreSQL connection and basic operations"""

import asyncio
import asyncpg
from typing import Dict, Any, List, Optional, Union
import json
from contextlib import asynccontextmanager


class DatabaseClient:
    """PostgreSQL database client with pgvector support"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.pool: Optional[asyncpg.Pool] = None
        
        # Connection parameters - ensure proper type conversion
        self.host = config.get('host', 'localhost')
        
        # Handle port conversion properly
        port_value = config.get('port', 5432)
        if isinstance(port_value, str):
            try:
                self.port = int(port_value)
            except ValueError:
                self.port = 5432
        else:
            self.port = port_value
            
        self.database = config.get('database', config.get('dbname', 'mtg'))
        self.user = config.get('user', 'postgres')
        self.password = config.get('password', 'postgres')
        
        # Pool configuration
        pool_config = config.get('connection_pool', {})
        self.min_connections = pool_config.get('min_connections', 2)
        self.max_connections = pool_config.get('max_connections', 10)
        self.timeout = pool_config.get('timeout', 30)
        
        # Schema and table configuration
        self.schemas = config.get('schemas', {})
        self.tables = config.get('tables', {})
    
    async def connect(self):
        """Establish database connection pool"""
        try:
            self.pool = await asyncpg.create_pool(
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.user,
                password=self.password,
                min_size=self.min_connections,
                max_size=self.max_connections,
                command_timeout=self.timeout
            )
            
            # Test connection and setup
            async with self.pool.acquire() as conn:
                # Enable pgvector extension
                await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")

                # Compat schéma : si la base stocke la légalité Commander dans
                # 'legal_commander' (TEXT) au lieu de 'legalities' (JSONB) attendu
                # par les agents, on ajoute/renseigne 'legalities' de façon idempotente.
                await conn.execute("ALTER TABLE cards ADD COLUMN IF NOT EXISTS legalities JSONB;")
                # Les requêtes attendent une colonne 'id' ; la base importée utilise 'scry_id'.
                try:
                    await conn.execute("ALTER TABLE cards ADD COLUMN IF NOT EXISTS id UUID;")
                    await conn.execute("UPDATE cards SET id = scry_id WHERE id IS NULL;")
                except Exception as _e:
                    print(f"[compat] colonne id depuis scry_id ignorée: {_e}")
                try:
                    await conn.execute(
                        "UPDATE cards SET legalities = jsonb_build_object('commander', legal_commander) "
                        "WHERE legalities IS NULL AND legal_commander IS NOT NULL;"
                    )
                except Exception as _e:
                    print(f"[compat] legalities depuis legal_commander ignoré: {_e}")
                
                # Test basic connectivity
                result = await conn.fetchval("SELECT version();")
                print(f"Connected to PostgreSQL: {result}")
                
        except Exception as e:
            raise ConnectionError(f"Failed to connect to database: {e}")
    
    async def disconnect(self):
        """Close database connection pool"""
        if self.pool:
            await self.pool.close()
            self.pool = None
    
    @asynccontextmanager
    async def get_connection(self):
        """Get a database connection from the pool"""
        if not self.pool:
            raise RuntimeError("Database not connected")
        
        async with self.pool.acquire() as conn:
            yield conn
    
    async def execute_query(self, query: str, params: Optional[List] = None) -> List[Dict[str, Any]]:
        """Execute a SELECT query and return results as dictionaries"""
        async with self.get_connection() as conn:
            if params:
                rows = await conn.fetch(query, *params)
            else:
                rows = await conn.fetch(query)
            
            return [dict(row) for row in rows]
    
    async def execute_command(self, command: str, params: Optional[List] = None) -> str:
        """Execute an INSERT/UPDATE/DELETE command"""
        async with self.get_connection() as conn:
            if params:
                result = await conn.execute(command, *params)
            else:
                result = await conn.execute(command)
            
            return result
    
    async def fetch_one(self, query: str, params: Optional[List] = None) -> Optional[Dict[str, Any]]:
        """Fetch a single row"""
        async with self.get_connection() as conn:
            if params:
                row = await conn.fetchrow(query, *params)
            else:
                row = await conn.fetchrow(query)
            
            return dict(row) if row else None
    
    async def fetch_value(self, query: str, params: Optional[List] = None) -> Any:
        """Fetch a single value"""
        async with self.get_connection() as conn:
            if params:
                return await conn.fetchval(query, *params)
            else:
                return await conn.fetchval(query)
    
    async def insert_card(self, card_data: Dict[str, Any]) -> bool:
        """Insert a card into the cards table"""
        try:
            query = """
                INSERT INTO cards (
                    id, name, mana_cost, cmc, color_identity, type_line,
                    oracle_text, power, toughness, legalities, price_usd,
                    edhrec_rank, set_code, rarity, embedding
                ) VALUES (
                    $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15
                ) ON CONFLICT (id) DO UPDATE SET
                    price_usd = EXCLUDED.price_usd,
                    edhrec_rank = EXCLUDED.edhrec_rank,
                    embedding = EXCLUDED.embedding
            """
            
            params = [
                card_data.get('id'),
                card_data.get('name'),
                card_data.get('mana_cost'),
                card_data.get('cmc', 0),
                card_data.get('color_identity', ''),
                card_data.get('type_line'),
                card_data.get('oracle_text'),
                card_data.get('power'),
                card_data.get('toughness'),
                json.dumps(card_data.get('legalities', {})),
                card_data.get('price_usd', 0.0),  # Default to 0.0 for price
                card_data.get('edhrec_rank', 0),  # Default to 0 for rank
                card_data.get('set_code'),
                card_data.get('rarity'),
                None  # embedding - set to None since we don't have embeddings in source data
            ]
            
            await self.execute_command(query, params)
            return True
            
        except Exception as e:
            print(f"Failed to insert card {card_data.get('name', 'Unknown')}: {e}")
            return False
    
    async def insert_rule(self, rule_data: Dict[str, Any]) -> bool:
        """Insert a rule into the rules table"""
        try:
            query = """
                INSERT INTO rules (
                    rule_number, rule_text, category, subcategory,
                    rule_embedding, examples, related_rules
                ) VALUES (
                    $1, $2, $3, $4, $5, $6, $7
                ) ON CONFLICT (rule_number) DO UPDATE SET
                    rule_text = EXCLUDED.rule_text,
                    rule_embedding = EXCLUDED.rule_embedding,
                    examples = EXCLUDED.examples,
                    related_rules = EXCLUDED.related_rules
            """
            
            params = [
                rule_data.get('rule_number'),
                rule_data.get('rule_text'),
                rule_data.get('category'),
                rule_data.get('subcategory'),
                rule_data.get('rule_embedding'),  # pgvector embedding
                json.dumps(rule_data.get('examples', [])),
                json.dumps(rule_data.get('related_rules', []))
            ]
            
            await self.execute_command(query, params)
            return True
            
        except Exception as e:
            print(f"Failed to insert rule {rule_data.get('rule_number', 'Unknown')}: {e}")
            return False
    
    async def create_tables(self):
        """Create necessary tables if they don't exist"""
        
        # Cards table
        cards_table = """
            CREATE TABLE IF NOT EXISTS cards (
                id UUID PRIMARY KEY,
                name TEXT NOT NULL,
                mana_cost TEXT,
                cmc INTEGER DEFAULT 0,
                color_identity TEXT DEFAULT '',
                type_line TEXT,
                oracle_text TEXT,
                power INTEGER,
                toughness INTEGER,
                legalities JSONB,
                price_usd DECIMAL(10,2),
                edhrec_rank INTEGER,
                set_code TEXT,
                rarity TEXT,
                embedding vector(768),
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW()
            );
            
            CREATE INDEX IF NOT EXISTS idx_cards_name ON cards(name);
            CREATE INDEX IF NOT EXISTS idx_cards_color_identity ON cards(color_identity);
            CREATE INDEX IF NOT EXISTS idx_cards_type_line ON cards(type_line);
            CREATE INDEX IF NOT EXISTS idx_cards_cmc ON cards(cmc);
            CREATE INDEX IF NOT EXISTS idx_cards_legalities ON cards USING GIN(legalities);
            CREATE INDEX IF NOT EXISTS idx_cards_embedding ON cards USING ivfflat (embedding vector_cosine_ops);
        """
        
        # Rules table
        rules_table = """
            CREATE TABLE IF NOT EXISTS rules (
                rule_number TEXT PRIMARY KEY,
                rule_text TEXT NOT NULL,
                category TEXT,
                subcategory TEXT,
                rule_embedding vector(768),
                examples JSONB,
                related_rules JSONB,
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW()
            );
            
            CREATE INDEX IF NOT EXISTS idx_rules_category ON rules(category);
            CREATE INDEX IF NOT EXISTS idx_rules_subcategory ON rules(subcategory);
            CREATE INDEX IF NOT EXISTS idx_rules_embedding ON rules USING ivfflat (rule_embedding vector_cosine_ops);
        """
        
        # Banlist table
        banlist_table = """
            CREATE TABLE IF NOT EXISTS banlist (
                card_name TEXT PRIMARY KEY,
                format TEXT NOT NULL,
                banned_date DATE,
                reason TEXT,
                created_at TIMESTAMP DEFAULT NOW()
            );
            
            CREATE INDEX IF NOT EXISTS idx_banlist_format ON banlist(format);
        """
        
        async with self.get_connection() as conn:
            await conn.execute(cards_table)
            await conn.execute(rules_table)
            await conn.execute(banlist_table)
    
    async def get_table_stats(self) -> Dict[str, Any]:
        """Get statistics about database tables"""
        stats = {}
        
        tables_to_check = ['cards', 'rules', 'banlist']
        
        for table in tables_to_check:
            try:
                count = await self.fetch_value(f"SELECT COUNT(*) FROM {table}")
                stats[table] = {'count': count}
                
                if table == 'cards':
                    # Additional card statistics
                    commanders_count = await self.fetch_value(
                        "SELECT COUNT(*) FROM cards WHERE type_line LIKE '%Legendary%Creature%'"
                    )
                    stats[table]['commanders'] = commanders_count
                    
                    avg_price = await self.fetch_value(
                        "SELECT AVG(price_usd) FROM cards WHERE price_usd IS NOT NULL"
                    )
                    stats[table]['avg_price'] = float(avg_price) if avg_price else 0
                
            except Exception as e:
                stats[table] = {'error': str(e)}
        
        return stats
