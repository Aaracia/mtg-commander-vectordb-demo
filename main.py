#!/usr/bin/env python3
"""
Multi-Agent MTG Commander Deck Generator
Main entry point for the application
"""

import asyncio
import sys
import argparse
from pathlib import Path
from typing import Dict, Any, Optional

from utils.logging import setup_logging
from utils.validation import DeckRequest
from config import ConfigManager
from db.client import DatabaseClient
from orchestrator.orchestrator import Orchestrator


class MTGCommanderGenerator:
    """Main application class for MTG Commander deck generation"""
    
    def __init__(self, config_path: str = "config/config.yaml"):
        self.config_path = config_path
        self.config: Optional[ConfigManager] = None
        self.db_client: Optional[DatabaseClient] = None
        self.orchestrator: Optional[Orchestrator] = None
        self.logger = None
    
    async def initialize(self) -> bool:
        """Initialize all components"""
        try:
            # Load configuration
            self.config = ConfigManager(self.config_path)
            
            # Setup logging
            self.logger = setup_logging(self.config.get_logging_config())
            self.logger.info("Starting MTG Commander Deck Generator")
            
            # Initialize database connection
            self.db_client = DatabaseClient(self.config.get_database_config())
            await self.db_client.connect()
            
            # Initialize orchestrator with all agents
            self.orchestrator = Orchestrator(
                config=self.config,
                db_client=self.db_client,
                logger=self.logger
            )
            await self.orchestrator.initialize()
            
            self.logger.info("Initialization completed successfully")
            return True
            
        except Exception as e:
            if self.logger:
                self.logger.error(f"Initialization failed: {e}")
            else:
                print(f"Initialization failed: {e}")
            return False
    
    async def generate_deck(self, request: DeckRequest) -> Dict[str, Any]:
        """Generate a Commander deck based on the request"""
        try:
            self.logger.info(f"Starting deck generation for {request.colors} {request.strategy}")
            
            # Run the orchestrator workflow
            result = await self.orchestrator.run_workflow(request)
            
            self.logger.info("Deck generation completed successfully")
            return result
            
        except Exception as e:
            self.logger.error(f"Deck generation failed: {e}")
            raise
    
    async def cleanup(self):
        """Cleanup resources"""
        if self.orchestrator:
            await self.orchestrator.cleanup()
        if self.db_client:
            await self.db_client.disconnect()
        if self.logger:
            self.logger.info("Cleanup completed")


async def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description="MTG Commander Deck Generator")
    parser.add_argument("--config", default="config/config.yaml", help="Configuration file path")
    parser.add_argument("--colors", required=True, help="Color identity (e.g., WU, BGR, WUBRG)")
    parser.add_argument("--strategy", required=True, help="Deck strategy (e.g., aggro, control, combo)")
    parser.add_argument("--budget", type=int, default=200, help="Budget in USD")
    parser.add_argument("--language", default="en", choices=["en", "fr"], help="Output language")
    parser.add_argument("--commander", help="Specific commander name (optional)")
    parser.add_argument("--power-level", type=int, default=7, choices=range(1, 11), help="Power level 1-10")
    parser.add_argument("--output", help="Output file prefix (optional)")
    
    args = parser.parse_args()
    
    # Create deck request
    request = DeckRequest(
        colors=args.colors.upper(),
        strategy=args.strategy.lower(),
        budget=args.budget,
        language=args.language,
        commander=args.commander,
        power_level=args.power_level,
        output_prefix=args.output
    )
    
    # Initialize and run generator
    generator = MTGCommanderGenerator(args.config)
    
    try:
        # Initialize
        if not await generator.initialize():
            sys.exit(1)
        
        # Generate deck
        result = await generator.generate_deck(request)
        
        # Print summary
        print("\n" + "="*60)
        print("DECK GENERATION COMPLETED")
        print("="*60)
        print(f"Commander: {result.get('commander', {}).get('name', 'Unknown')}")
        print(f"Colors: {result.get('colors', 'Unknown')}")
        print(f"Strategy: {result.get('strategy', 'Unknown')}")
        print(f"Total Cards: {result.get('stats', {}).get('total_cards', 0)}")
        print(f"Estimated Budget: ${result.get('stats', {}).get('estimated_price', 0)}")
        
        if result.get('exports'):
            print(f"\nExported files:")
            for export_file in result['exports']:
                print(f"  - {export_file}")
        
        print("\n" + "="*60)
        
    except KeyboardInterrupt:
        print("\nOperation cancelled by user")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
    finally:
        await generator.cleanup()


if __name__ == "__main__":
    # Ensure we're in the correct directory
    project_root = Path(__file__).parent
    sys.path.insert(0, str(project_root))
    
    # Run the main function
    asyncio.run(main())
