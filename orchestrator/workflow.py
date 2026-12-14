"""Workflow Engine - Manages agent execution order and dependencies"""

import asyncio
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from enum import Enum
import time

from utils.types import Message, State, Result


class WorkflowStatus(Enum):
    """Workflow execution status"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"


@dataclass
class AgentExecution:
    """Represents an agent execution in the workflow"""
    agent_name: str
    status: WorkflowStatus
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    result: Optional[Result] = None
    error: Optional[str] = None
    retry_count: int = 0


class WorkflowEngine:
    """Manages the execution of agents in a defined workflow"""
    
    def __init__(self, agent_order: List[str], parallel_agents: List[str], logger):
        self.agent_order = agent_order
        self.parallel_agents = parallel_agents
        self.logger = logger
        
        # Execution tracking
        self.executions: Dict[str, AgentExecution] = {}
        self.workflow_status = WorkflowStatus.PENDING
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None
        
    async def execute(self, agents: Dict[str, Any], initial_state: State, 
                     timeout: int = 300) -> Dict[str, Any]:
        """Execute the complete workflow"""
        
        self.start_time = time.time()
        self.workflow_status = WorkflowStatus.RUNNING
        
        try:
            self.logger.info("Starting workflow execution")
            
            # Initialize execution tracking
            for agent_name in self.agent_order:
                self.executions[agent_name] = AgentExecution(
                    agent_name=agent_name,
                    status=WorkflowStatus.PENDING
                )
            
            # Execute agents in order
            current_state = initial_state
            results = {}
            
            for agent_name in self.agent_order:
                self.logger.info(f"Executing agent: {agent_name}")
                
                # Check if this agent can run in parallel
                if agent_name in self.parallel_agents:
                    # TODO: Implement parallel execution
                    pass
                
                # Execute agent
                execution = self.executions[agent_name]
                execution.status = WorkflowStatus.RUNNING
                execution.start_time = time.time()
                
                try:
                    # Create input message from current state
                    input_msg = Message(current_state.data)
                    
                    # Run agent with timeout
                    agent = agents[agent_name]
                    result = await asyncio.wait_for(
                        agent.run(input_msg, current_state),
                        timeout=120 if agent_name == 'commander_search' else 60  # Extended timeout for commander search
                    )
                    
                    execution.end_time = time.time()
                    execution.result = result
                    
                    if result.success:
                        execution.status = WorkflowStatus.COMPLETED
                        
                        # Update state with agent results
                        current_state.update({agent_name: result.data})
                        results[agent_name] = result.data
                        
                        self.logger.info(f"Agent {agent_name} completed successfully")
                        
                    else:
                        execution.status = WorkflowStatus.FAILED
                        execution.error = result.error
                        
                        # Handle failure based on configuration
                        if self._should_stop_on_failure(agent_name):
                            raise Exception(f"Agent {agent_name} failed: {result.error}")
                        else:
                            self.logger.warning(f"Agent {agent_name} failed but continuing: {result.error}")
                            results[agent_name] = {'error': result.error}
                
                except asyncio.TimeoutError:
                    execution.status = WorkflowStatus.TIMEOUT
                    execution.end_time = time.time()
                    execution.error = "Agent execution timed out"
                    
                    self.logger.error(f"Agent {agent_name} timed out")
                    
                    if self._should_stop_on_failure(agent_name):
                        raise Exception(f"Agent {agent_name} timed out")
                    else:
                        results[agent_name] = {'error': 'timeout'}
                
                except Exception as e:
                    execution.status = WorkflowStatus.FAILED
                    execution.end_time = time.time()
                    execution.error = str(e)
                    
                    self.logger.error(f"Agent {agent_name} failed with exception: {e}")
                    
                    if self._should_stop_on_failure(agent_name):
                        raise
                    else:
                        results[agent_name] = {'error': str(e)}
            
            # Finalize workflow
            self.workflow_status = WorkflowStatus.COMPLETED
            self.end_time = time.time()
            
            # Build final result
            final_result = self._build_final_result(results, current_state)
            
            self.logger.info(f"Workflow completed in {self.end_time - self.start_time:.2f} seconds")
            return final_result
            
        except Exception as e:
            self.workflow_status = WorkflowStatus.FAILED
            self.end_time = time.time()
            self.logger.error(f"Workflow failed: {e}")
            raise
    
    def _should_stop_on_failure(self, agent_name: str) -> bool:
        """Determine if workflow should stop when an agent fails"""
        
        # Critical agents that must succeed
        critical_agents = ['commander_search', 'legality']
        
        return agent_name in critical_agents
    
    def _build_final_result(self, agent_results: Dict[str, Any], final_state: State) -> Dict[str, Any]:
        """Build the final workflow result"""
        
        # Extract key information from agent results
        commander = agent_results.get('commander_search', {})
        synergy_result = agent_results.get('synergy_search', {})
        packages = synergy_result.get('packages', []) if isinstance(synergy_result, dict) else []
        mana_base = agent_results.get('mana_base', {})
        stats = agent_results.get('stats', {})
        legality = agent_results.get('legality', {})
        formatted_output = agent_results.get('i18n', {})
        
        # Build complete deck
        deck = self._assemble_deck(commander, synergy_result, mana_base)
        
        # Calculate final statistics
        final_stats = self._calculate_final_stats(deck, stats)
        
        # Prepare exports
        exports = self._prepare_exports(deck, formatted_output, final_state)
        
        # Handle commander result safely
        commander_info = {}
        if isinstance(commander, dict) and commander.get('commanders'):
            commander_info = commander['commanders'][0]
        elif isinstance(commander, list) and commander:
            commander_info = commander[0] if isinstance(commander[0], dict) else {}
            
        return {
            'deck': deck,
            'commander': commander_info,
            'strategy': final_state.get('strategy'),
            'colors': final_state.get('colors'),
            'packages': packages,
            'mana_base': mana_base,
            'stats': final_stats,
            'legality': legality,
            'exports': exports,
            'workflow_summary': self._get_workflow_summary(),
            'agent_results': agent_results
        }
    
    def _assemble_deck(self, commander_result: Dict, packages_result: Dict, 
                      mana_base_result: Dict) -> Dict[str, Any]:
        """Assemble the complete deck from agent results"""
        
        deck = {
            'commander': None,
            'main_deck': [],
            'total_cards': 0,
            'categories': {},
            'packages': [],
            'by_card_type': {}
        }
        
        # Add commander
        if isinstance(commander_result, dict) and commander_result.get('commanders'):
            deck['commander'] = commander_result['commanders'][0]
        
        # Add cards from packages
        packages_list = packages_result.get('packages', []) if isinstance(packages_result, dict) else []
        self.logger.info(f"Processing {len(packages_list)} packages from synergy_search")
        
        # Store packages for HTML generation (mechanics-based organization)
        deck['packages'] = packages_list
        
        for package in packages_list:
            if isinstance(package, dict):
                package_cards = package.get('cards', [])
                deck['main_deck'].extend(package_cards)
                deck['categories'][package.get('name', 'Unknown')] = len(package_cards)
                self.logger.info(f"Added {len(package_cards)} cards from package '{package.get('name', 'Unknown')}'")
            else:
                self.logger.warning(f"Package is not a dict: {type(package)}")
        
        self.logger.info(f"Total main deck cards after packages: {len(deck['main_deck'])}")
        
        # Add mana base
        mana_base_cards = mana_base_result.get('recommended_lands', []) if isinstance(mana_base_result, dict) else []
        mana_rocks = mana_base_result.get('recommended_rocks', []) if isinstance(mana_base_result, dict) else []
        
        deck['main_deck'].extend(mana_base_cards)
        # Les mana rocks sont déjà fournis par le package Ramp : on ne les rajoute pas
        # (évite les doublons et le dépassement de 100 cartes).
        
        deck['categories']['Lands'] = len(mana_base_cards)
        deck['categories']['Mana Rocks'] = len(mana_rocks)
        
        # Ajuster à exactement 99 cartes hors commandant (Commander = 100 au total).
        # On tronque l'excédent (terrains de base en fin de liste) ou on complète avec des basics.
        target = 99
        if len(deck['main_deck']) > target:
            deck['main_deck'] = deck['main_deck'][:target]
        elif len(deck['main_deck']) < target and mana_base_cards:
            # compléter avec des copies du dernier terrain de base
            basic = next((c for c in reversed(mana_base_cards) if 'basic' in (c.get('type_line') or '').lower() or c.get('name') in ('Plains','Island','Swamp','Mountain','Forest')), mana_base_cards[-1])
            while len(deck['main_deck']) < target:
                deck['main_deck'].append(dict(basic))
        
        # Create card type organization (new hybrid approach)
        deck['by_card_type'] = self._organize_by_card_type(deck['main_deck'])
        
        # Update total
        deck['total_cards'] = len(deck['main_deck']) + (1 if deck['commander'] else 0)
        
        return deck
    
    def _organize_by_card_type(self, cards: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """Organize cards by their type for hybrid view"""
        
        type_groups = {
            'Creatures': [],
            'Artifacts': [],
            'Enchantments': [],
            'Instants': [],
            'Sorceries': [],
            'Planeswalkers': [],
            'Lands': [],
            'Other': []
        }
        
        for card in cards:
            if not isinstance(card, dict):
                continue
                
            type_line = card.get('type_line', '').lower()
            
            # Categorize by primary type
            if 'creature' in type_line:
                type_groups['Creatures'].append(card)
            elif 'artifact' in type_line:
                type_groups['Artifacts'].append(card)
            elif 'enchantment' in type_line:
                type_groups['Enchantments'].append(card)
            elif 'instant' in type_line:
                type_groups['Instants'].append(card)
            elif 'sorcery' in type_line:
                type_groups['Sorceries'].append(card)
            elif 'planeswalker' in type_line:
                type_groups['Planeswalkers'].append(card)
            elif 'land' in type_line:
                type_groups['Lands'].append(card)
            else:
                type_groups['Other'].append(card)
        
        # Remove empty categories
        return {k: v for k, v in type_groups.items() if v}
    
    
    def _calculate_final_stats(self, deck: Dict[str, Any], stats_result: Dict) -> Dict[str, Any]:
        """Calculate final deck statistics"""
        
        base_stats = stats_result.get('metrics', {}) if isinstance(stats_result, dict) else {}
        
        # Add deck composition stats
        total_cards = deck['total_cards']
        estimated_price = 0.0
        for card in deck['main_deck']:
            if isinstance(card, dict):
                price = card.get('price_usd', 0)
                if price:
                    estimated_price += float(price)
        if deck['commander'] and isinstance(deck['commander'], dict):
            commander_price = deck['commander'].get('price_usd', 0)
            if isinstance(commander_price, (int, float)):
                estimated_price += float(commander_price)
            else:
                # Handle Decimal type
                estimated_price += float(commander_price) if commander_price else 0
        
        final_stats = {
            **base_stats,
            'total_cards': total_cards,
            'estimated_price': round(estimated_price, 2),
            'categories': deck['categories'],
            'deck_composition': {
                'creatures': len([c for c in deck['main_deck'] if isinstance(c, dict) and 'Creature' in c.get('type_line', '')]),
                'instants': len([c for c in deck['main_deck'] if isinstance(c, dict) and 'Instant' in c.get('type_line', '')]),
                'sorceries': len([c for c in deck['main_deck'] if isinstance(c, dict) and 'Sorcery' in c.get('type_line', '')]),
                'artifacts': len([c for c in deck['main_deck'] if isinstance(c, dict) and 'Artifact' in c.get('type_line', '')]),
                'enchantments': len([c for c in deck['main_deck'] if isinstance(c, dict) and 'Enchantment' in c.get('type_line', '')]),
                'planeswalkers': len([c for c in deck['main_deck'] if isinstance(c, dict) and 'Planeswalker' in c.get('type_line', '')]),
                'lands': len([c for c in deck['main_deck'] if isinstance(c, dict) and 'Land' in c.get('type_line', '')])
            }
        }
        
        return final_stats
    
    def _prepare_exports(self, deck: Dict[str, Any], i18n_result: Dict, 
                        state: State) -> List[str]:
        """Prepare and create export files"""
        
        import json
        import os
        
        exports = []
        workflow_id = state.get('workflow_id', 'deck')
        
        # Ensure export directory exists
        os.makedirs("data/exports", exist_ok=True)
        
        # Prepare export data
        export_data = {
            'deck': deck,
            'metadata': {
                'workflow_id': workflow_id,
                'generated_at': state.get('created_at', ''),
                'commander': deck.get('commander', {}),
                'total_cards': deck.get('total_cards', 0),
                'strategy': state.get('strategy', ''),
                'colors': state.get('colors', ''),
                'estimated_price': deck.get('estimated_price', 0)
            },
            'i18n': i18n_result
        }
        
        # JSON export
        json_file = f"data/exports/{workflow_id}.json"
        try:
            # Convert Decimal types to float for JSON serialization
            json_safe_data = self._convert_decimals_to_float(export_data)
            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump(json_safe_data, f, indent=2, ensure_ascii=False)
            exports.append(json_file)
            self.logger.info(f"Created JSON export: {json_file}")
        except Exception as e:
            self.logger.error(f"Failed to create JSON export: {e}")
        
        # Markdown export
        md_file = f"data/exports/{workflow_id}.md"
        try:
            with open(md_file, 'w', encoding='utf-8') as f:
                f.write(self._generate_markdown_deck(deck, export_data['metadata']))
            exports.append(md_file)
            self.logger.info(f"Created Markdown export: {md_file}")
        except Exception as e:
            self.logger.error(f"Failed to create Markdown export: {e}")
        
        # HTML export with card images
        html_file = f"data/exports/{workflow_id}.html"
        try:
            with open(html_file, 'w', encoding='utf-8') as f:
                f.write(self._generate_html_deck(deck, export_data['metadata']))
            exports.append(html_file)
            self.logger.info(f"Created HTML export: {html_file}")
        except Exception as e:
            self.logger.error(f"Failed to create HTML export: {e}")
        
        return exports
    
    def _convert_decimals_to_float(self, obj):
        """Recursively convert Decimal objects to float for JSON serialization"""
        import decimal
        
        if isinstance(obj, decimal.Decimal):
            return float(obj)
        elif isinstance(obj, dict):
            return {key: self._convert_decimals_to_float(value) for key, value in obj.items()}
        elif isinstance(obj, list):
            return [self._convert_decimals_to_float(item) for item in obj]
        else:
            return obj
    
    def _generate_markdown_deck(self, deck: Dict[str, Any], metadata: Dict[str, Any]) -> str:
        """Generate markdown representation of the deck"""
        
        md_content = []
        
        # Header
        md_content.append(f"# MTG Commander Deck")
        md_content.append(f"")
        md_content.append(f"**Commander:** {metadata.get('commander', {}).get('name', 'Unknown')}")
        md_content.append(f"**Colors:** {metadata.get('colors', 'Unknown')}")
        md_content.append(f"**Strategy:** {metadata.get('strategy', 'Unknown')}")
        md_content.append(f"**Total Cards:** {metadata.get('total_cards', 0)}")
        md_content.append(f"**Estimated Price:** ${metadata.get('estimated_price', 0)}")
        md_content.append(f"**Generated:** {metadata.get('generated_at', 'Unknown')}")
        md_content.append(f"")
        
        # Commander section
        commander = deck.get('commander')
        if commander:
            md_content.append(f"## Commander")
            md_content.append(f"")
            if isinstance(commander, dict):
                md_content.append(f"- **{commander.get('name', 'Unknown')}**")
                if commander.get('mana_cost'):
                    md_content.append(f"  - Mana Cost: {commander.get('mana_cost')}")
                if commander.get('type_line'):
                    md_content.append(f"  - Type: {commander.get('type_line')}")
            md_content.append(f"")
        
        # Main deck sections
        md_content.append(f"## Main Deck ({len(deck.get('main_deck', []))} cards)")
        md_content.append(f"")
        
        # Group cards by category
        categories = deck.get('categories', {})
        main_deck = deck.get('main_deck', [])
        
        if categories:
            for category, count in categories.items():
                md_content.append(f"### {category} ({count} cards)")
                md_content.append(f"")
                
                # List some cards from this category (simplified)
                category_cards = main_deck[:min(count, 10)]  # Show first 10 cards
                for card in category_cards:
                    if isinstance(card, dict):
                        card_name = card.get('name', 'Unknown Card')
                        mana_cost = card.get('mana_cost', '')
                        md_content.append(f"- {card_name} {mana_cost}")
                
                if count > 10:
                    md_content.append(f"- ... and {count - 10} more cards")
                
                md_content.append(f"")
        else:
            # If no categories, just list all cards
            for card in main_deck[:20]:  # Show first 20 cards
                if isinstance(card, dict):
                    card_name = card.get('name', 'Unknown Card')
                    mana_cost = card.get('mana_cost', '')
                    md_content.append(f"- {card_name} {mana_cost}")
            
            if len(main_deck) > 20:
                md_content.append(f"- ... and {len(main_deck) - 20} more cards")
            md_content.append(f"")
        
        # Statistics
        md_content.append(f"## Deck Statistics")
        md_content.append(f"")
        md_content.append(f"- **Total Cards:** {deck.get('total_cards', 0)}")
        md_content.append(f"- **Estimated Price:** ${deck.get('estimated_price', 0)}")
        
        composition = deck.get('deck_composition', {})
        if composition:
            md_content.append(f"- **Composition:**")
            for card_type, count in composition.items():
                if count > 0:
                    md_content.append(f"  - {card_type.title()}: {count}")
        
        return "\n".join(md_content)
    
    def _generate_html_deck(self, deck: Dict[str, Any], metadata: Dict[str, Any]) -> str:
        """Generate HTML representation of the deck with card images"""
        
        html_content = []
        
        # HTML header with modern, attractive design
        html_content.append("""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MTG Commander Deck</title>
    <link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@400;600;700&family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        
        body { 
            font-family: 'Inter', sans-serif; 
            background: linear-gradient(135deg, #0f0f23 0%, #1a1a2e 50%, #16213e 100%);
            color: #fff; 
            min-height: 100vh;
            line-height: 1.6;
        }
        
        .container { 
            max-width: 1400px; 
            margin: 0 auto; 
            padding: 40px 20px;
            background: rgba(22, 33, 62, 0.95);
            backdrop-filter: blur(10px);
            border-radius: 20px;
            margin-top: 20px;
            margin-bottom: 20px;
            box-shadow: 0 20px 40px rgba(0, 0, 0, 0.3);
        }
        
        .header { 
            text-align: center; 
            margin-bottom: 50px;
            position: relative;
        }
        
        .header h1 { 
            font-family: 'Cinzel', serif; 
            font-size: 3.5rem; 
            font-weight: 700;
            background: linear-gradient(45deg, #ffd700, #ffed4e, #fff);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            margin-bottom: 10px;
            text-shadow: 0 0 30px rgba(255, 215, 0, 0.3);
        }
        
        .header .subtitle {
            font-size: 1.2rem;
            color: #87ceeb;
            font-weight: 300;
            letter-spacing: 2px;
            text-transform: uppercase;
        }
        
        .metadata { 
            display: grid; 
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); 
            gap: 25px; 
            margin-bottom: 50px;
        }
        
        .metadata-item {
            background: linear-gradient(135deg, rgba(255, 255, 255, 0.1), rgba(255, 255, 255, 0.05));
            padding: 20px;
            border-radius: 15px;
            border: 1px solid rgba(255, 215, 0, 0.2);
            transition: all 0.3s ease;
            text-align: center;
        }
        
        .metadata-item:hover {
            transform: translateY(-5px);
            box-shadow: 0 10px 25px rgba(255, 215, 0, 0.2);
            border-color: rgba(255, 215, 0, 0.4);
        }
        
        .metadata-item strong {
            display: block;
            color: #ffd700;
            font-size: 0.9rem;
            text-transform: uppercase;
            letter-spacing: 1px;
            margin-bottom: 8px;
            font-weight: 600;
        }
        
        .metadata-item span {
            font-size: 1.1rem;
            font-weight: 500;
        }
        
        .commander-section { 
            margin: 50px 0; 
            text-align: center;
            background: linear-gradient(135deg, rgba(255, 215, 0, 0.1), rgba(255, 215, 0, 0.05));
            padding: 40px;
            border-radius: 20px;
            border: 2px solid rgba(255, 215, 0, 0.3);
        }
        
        .commander-section h2 {
            font-family: 'Cinzel', serif;
            font-size: 2.5rem;
            color: #ffd700;
            margin-bottom: 30px;
            text-shadow: 0 0 20px rgba(255, 215, 0, 0.5);
        }
        
        .section { 
            margin: 50px 0;
            background: rgba(255, 255, 255, 0.02);
            padding: 30px;
            border-radius: 20px;
            border: 1px solid rgba(255, 255, 255, 0.1);
        }
        
        .section h2 { 
            font-family: 'Cinzel', serif;
            color: #ffd700; 
            font-size: 2.2rem;
            border-bottom: 3px solid transparent;
            background: linear-gradient(90deg, #ffd700, transparent) bottom/100% 3px no-repeat;
            padding-bottom: 15px;
            margin-bottom: 30px;
            text-shadow: 0 0 15px rgba(255, 215, 0, 0.3);
        }
        
        .section h3 { 
            color: #87ceeb; 
            margin: 30px 0 20px 0; 
            cursor: pointer; 
            user-select: none;
            font-size: 1.4rem;
            font-weight: 600;
            padding: 15px 20px;
            background: linear-gradient(135deg, rgba(135, 206, 235, 0.1), rgba(135, 206, 235, 0.05));
            border-radius: 10px;
            border-left: 4px solid #87ceeb;
            transition: all 0.3s ease;
        }
        
        .section h3:hover { 
            color: #b0e0e6;
            background: linear-gradient(135deg, rgba(135, 206, 235, 0.2), rgba(135, 206, 235, 0.1));
            transform: translateX(10px);
        }
        
        .section h3::before { 
            content: '▼ '; 
            font-size: 0.8em; 
            margin-right: 10px;
            transition: transform 0.3s ease;
        }
        
        .section h3.collapsed::before { 
            content: '▶ '; 
            transform: rotate(-90deg);
        }
        
        .cards-grid { 
            display: grid; 
            grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); 
            gap: 15px; 
            margin: 30px 0;
            opacity: 1;
            transition: all 0.5s ease;
        }
        
        .cards-grid.collapsed { 
            display: none;
            opacity: 0;
        }
        
        .card-item { 
            background: rgba(255, 255, 255, 0.02);
            border-radius: 8px; 
            padding: 10px; 
            text-align: center;
            border: none;
            transition: all 0.3s ease;
            position: relative;
            overflow: hidden;
        }
        
        .card-item::before {
            content: '';
            position: absolute;
            top: 0;
            left: -100%;
            width: 100%;
            height: 100%;
            background: linear-gradient(90deg, transparent, rgba(255, 215, 0, 0.05), transparent);
            transition: left 0.5s ease;
        }
        
        .card-item:hover::before {
            left: 100%;
        }
        
        .card-item:hover {
            transform: translateY(-5px) scale(1.01);
            box-shadow: 0 10px 25px rgba(0, 0, 0, 0.2);
            background: rgba(255, 255, 255, 0.05);
        }
        
        .card-name { 
            font-weight: 600; 
            color: #ffd700; 
            margin-bottom: 6px;
            font-size: 1rem;
            text-shadow: 0 0 8px rgba(255, 215, 0, 0.2);
        }
        
        .card-cost { 
            color: #87ceeb; 
            font-size: 0.9rem;
            font-weight: 500;
            margin-bottom: 4px;
        }
        
        .card-type { 
            color: #ccc; 
            font-size: 0.8rem; 
            margin-top: 6px;
            font-style: italic;
        }
        
        .card-image { 
            width: 200px; 
            height: 280px; 
            object-fit: cover; 
            border-radius: 8px; 
            margin-bottom: 10px;
            transition: all 0.3s ease;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.2);
            border: 1px solid rgba(255, 255, 255, 0.1);
        }
        
        .card-image:hover {
            transform: scale(1.03);
            box-shadow: 0 8px 25px rgba(0, 0, 0, 0.3);
            border-color: rgba(255, 215, 0, 0.3);
        }
        
        .card-placeholder { 
            width: 200px; 
            height: 280px; 
            background: linear-gradient(135deg, rgba(255, 255, 255, 0.05), rgba(255, 255, 255, 0.02));
            border: 1px dashed rgba(255, 215, 0, 0.2); 
            border-radius: 8px; 
            display: flex; 
            align-items: center; 
            justify-content: center; 
            text-align: center; 
            margin-bottom: 10px; 
            font-weight: 600;
            color: #ffd700;
            transition: all 0.3s ease;
        }
        
        .card-placeholder:hover {
            border-color: rgba(255, 215, 0, 0.4);
            background: linear-gradient(135deg, rgba(255, 215, 0, 0.05), rgba(255, 215, 0, 0.02));
        }
        
        .toggle-all { 
            margin: 30px 0; 
            text-align: center;
        }
        
        .toggle-btn { 
            background: linear-gradient(135deg, #ffd700, #ffed4e);
            color: #1a1a2e; 
            border: none; 
            padding: 15px 30px; 
            border-radius: 25px; 
            cursor: pointer; 
            font-weight: 600;
            font-size: 1rem;
            text-transform: uppercase;
            letter-spacing: 1px;
            transition: all 0.3s ease;
            box-shadow: 0 5px 15px rgba(255, 215, 0, 0.3);
        }
        
        .toggle-btn:hover { 
            background: linear-gradient(135deg, #ffed4e, #fff);
            transform: translateY(-3px);
            box-shadow: 0 8px 25px rgba(255, 215, 0, 0.4);
        }
        
        .toggle-btn:active {
            transform: translateY(-1px);
        }
        
        /* Animations */
        @keyframes fadeInUp {
            from {
                opacity: 0;
                transform: translateY(30px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }
        
        .card-item {
            animation: fadeInUp 0.6s ease forwards;
        }
        
        .card-item:nth-child(even) {
            animation-delay: 0.1s;
        }
        
        /* Responsive Design */
        @media (max-width: 768px) {
            .container { padding: 20px 15px; margin-top: 10px; }
            .header h1 { font-size: 2.5rem; }
            .cards-grid { grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 12px; }
            .card-image, .card-placeholder { width: 180px; height: 252px; }
            .metadata { grid-template-columns: 1fr; }
        }
        
        @media (max-width: 480px) {
            .header h1 { font-size: 2rem; }
            .cards-grid { grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 10px; }
            .card-image, .card-placeholder { width: 160px; height: 224px; }
            .section { padding: 20px; }
        }
    </style>
    <script>
        function toggleSection(element) {
            const grid = element.nextElementSibling;
            if (grid && grid.classList.contains('cards-grid')) {
                grid.style.display = grid.style.display === 'none' ? 'grid' : 'none';
                element.style.cursor = 'pointer';
            }
        }
        
        function toggleAllSections() {
            const grids = document.querySelectorAll('.cards-grid');
            const anyVisible = Array.from(grids).some(grid => grid.style.display !== 'none');
            
            grids.forEach(grid => {
                grid.style.display = anyVisible ? 'none' : 'grid';
            });
        }
        
        function showView(viewType) {
            const mechanicsView = document.getElementById('mechanics-view');
            const typesView = document.getElementById('types-view');
            const mechanicsBtn = document.getElementById('mechanics-btn');
            const typesBtn = document.getElementById('types-btn');
            
            if (viewType === 'mechanics') {
                mechanicsView.style.display = 'block';
                typesView.style.display = 'none';
                mechanicsBtn.style.background = 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)';
                mechanicsBtn.style.color = 'white';
                typesBtn.style.background = 'rgba(255, 255, 255, 0.1)';
                typesBtn.style.color = '#333';
            } else if (viewType === 'types') {
                mechanicsView.style.display = 'none';
                typesView.style.display = 'block';
                typesBtn.style.background = 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)';
                typesBtn.style.color = 'white';
                mechanicsBtn.style.background = 'rgba(255, 255, 255, 0.1)';
                mechanicsBtn.style.color = '#333';
            }
        }
        
        // Initialize all sections as expanded and set default view
        document.addEventListener('DOMContentLoaded', function() {
            const grids = document.querySelectorAll('.cards-grid');
            grids.forEach(grid => {
                grid.style.display = 'grid';
            });
            
            // Set mechanics view as default
            showView('mechanics');
        });
    </script>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>MTG Commander Deck</h1>
            <div class="subtitle">Deck Analysis & Card Gallery</div>
        </div>""")
        
        # Metadata section with improved styling
        html_content.append(f"""
        <div class="metadata">
            <div class="metadata-item">
                <strong>Commander</strong>
                <span>{metadata.get('commander', {}).get('name', 'Unknown')}</span>
            </div>
            <div class="metadata-item">
                <strong>Colors</strong>
                <span>{metadata.get('colors', 'Unknown')}</span>
            </div>
            <div class="metadata-item">
                <strong>Strategy</strong>
                <span>{metadata.get('strategy', 'Unknown')}</span>
            </div>
            <div class="metadata-item">
                <strong>Total Cards</strong>
                <span>{metadata.get('total_cards', 0)}</span>
            </div>
            <div class="metadata-item">
                <strong>Estimated Price</strong>
                <span>${metadata.get('estimated_price', 0)}</span>
            </div>
        </div>""")
        
        # Commander section with enhanced styling
        commander = deck.get('commander')
        if commander and isinstance(commander, dict):
            commander_name = commander.get('name', 'Unknown')
            commander_image_url = self._get_card_image_url(commander_name)
            
            html_content.append(f"""
        <div class="commander-section">
            <h2>⚔️ Commander ⚔️</h2>
            <div class="card-item">
                {self._generate_card_image_html(commander, commander_image_url)}
                <div class="card-name">{commander_name}</div>
                <div class="card-cost">{commander.get('mana_cost', '')}</div>
                <div class="card-type">{commander.get('type_line', '')}</div>
            </div>
        </div>""")
        
        # Main deck sections - hybrid view with both mechanics and card types
        main_deck = deck.get('main_deck', [])
        packages = deck.get('packages', [])  # Mechanics-based organization
        by_card_type = deck.get('by_card_type', {})  # Card type organization
        
        html_content.append(f"""
        <div class="section">
            <h2>📋 Main Deck ({len(main_deck)} cards)</h2>
            <div class="toggle-all">
                <button class="toggle-btn" onclick="toggleAllSections()">Toggle All Sections</button>
            </div>
            
            <!-- View Toggle Buttons -->
            <div style="text-align: center; margin: 20px 0;">
                <button class="toggle-btn" onclick="showView('mechanics')" id="mechanics-btn">🔧 By Mechanics</button>
                <button class="toggle-btn" onclick="showView('types')" id="types-btn" style="margin-left: 10px;">📑 By Card Types</button>
            </div>
        </div>
        
        <!-- Mechanics-based view -->
        <div id="mechanics-view" class="section">
            <h2>🔧 Organization by Mechanics</h2>""")
        
        if packages:
            # Use actual packages with their specific cards
            for package in packages:
                if isinstance(package, dict) and 'name' in package and 'cards' in package:
                    package_name = package['name']
                    package_cards = package['cards']
                    
                    if package_cards:
                        html_content.append(f"""
            <h3 onclick="toggleSection(this)">{package_name} ({len(package_cards)} cards)</h3>
            <div class="cards-grid">""")
                        
                        # Show ALL cards from this specific package
                        for card in package_cards:
                            if isinstance(card, dict):
                                card_name = card.get('name', 'Unknown Card')
                                card_image_url = self._get_card_image_url(card_name)
                                
                                html_content.append(f"""
                <div class="card-item">
                    {self._generate_card_image_html(card, card_image_url)}
                    <div class="card-name">{card_name}</div>
                    <div class="card-cost">{card.get('mana_cost', '')}</div>
                    <div class="card-type">{card.get('type_line', '')}</div>
                </div>""")
                        
                        html_content.append("            </div>")
        
        html_content.append("""        </div>
        
        <!-- Card type-based view -->
        <div id="types-view" class="section" style="display: none;">
            <h2>📑 Organization by Card Types</h2>""")
        
        # Add card type sections
        if by_card_type:
            for type_name, type_cards in by_card_type.items():
                if type_cards:
                    # Add emoji for each type
                    type_emoji = {
                        'Creatures': '🦄',
                        'Artifacts': '⚙️',
                        'Enchantments': '✨',
                        'Instants': '⚡',
                        'Sorceries': '🔮',
                        'Planeswalkers': '👑',
                        'Lands': '🏔️',
                        'Other': '❓'
                    }.get(type_name, '📜')
                    
                    html_content.append(f"""
            <h3 onclick="toggleSection(this)">{type_emoji} {type_name} ({len(type_cards)} cards)</h3>
            <div class="cards-grid">""")
                    
                    for card in type_cards:
                        if isinstance(card, dict):
                            card_name = card.get('name', 'Unknown Card')
                            card_image_url = self._get_card_image_url(card_name)
                            
                            html_content.append(f"""
                <div class="card-item">
                    {self._generate_card_image_html(card, card_image_url)}
                    <div class="card-name">{card_name}</div>
                    <div class="card-cost">{card.get('mana_cost', '')}</div>
                    <div class="card-type">{card.get('type_line', '')}</div>
                </div>""")
                    
                    html_content.append("            </div>")
        
        html_content.append("        </div>")
        
        # Footer
        html_content.append("""
    </div>
</body>
</html>""")
        
        return '\n'.join(html_content)
    
    def _get_card_image_url(self, card_name: str) -> str:
        """Get Scryfall image URL for a card"""
        if not card_name or card_name == 'Unknown Card':
            return None
        
        # Use Scryfall API for card images
        import urllib.parse
        encoded_name = urllib.parse.quote(card_name)
        return f"https://api.scryfall.com/cards/named?exact={encoded_name}&format=image&version=normal"
    
    def _generate_card_image_html(self, card: Dict[str, Any], image_url: str) -> str:
        """Generate HTML for a card image with fallback"""
        card_name = card.get('name', 'Unknown Card')
        
        # Show images for real cards (not mock cards)
        if image_url and (card.get('_real_card') or not card.get('_mock_card')):
            return f'<img loading="lazy" src="{image_url}" alt="{card_name}" class="card-image" onerror="this.style.display=\'none\'; this.nextElementSibling.style.display=\'flex\';"><div class="card-placeholder" style="display:none;">{card_name}</div>'
        else:
            return f'<div class="card-placeholder">{card_name}</div>'
    
    def _get_workflow_summary(self) -> Dict[str, Any]:
        """Get summary of workflow execution"""
        
        total_time = (self.end_time - self.start_time) if self.end_time and self.start_time else 0
        
        agent_summaries = {}
        for agent_name, execution in self.executions.items():
            agent_time = 0
            if execution.start_time and execution.end_time:
                agent_time = execution.end_time - execution.start_time
            
            agent_summaries[agent_name] = {
                'status': execution.status.value,
                'execution_time': round(agent_time, 2),
                'retry_count': execution.retry_count,
                'error': execution.error
            }
        
        return {
            'total_execution_time': round(total_time, 2),
            'workflow_status': self.workflow_status.value,
            'agents_executed': len([e for e in self.executions.values() if e.status != WorkflowStatus.PENDING]),
            'successful_agents': len([e for e in self.executions.values() if e.status == WorkflowStatus.COMPLETED]),
            'failed_agents': len([e for e in self.executions.values() if e.status == WorkflowStatus.FAILED]),
            'agent_details': agent_summaries
        }
    
    def get_status(self) -> Dict[str, Any]:
        """Get current workflow status"""
        
        return {
            'status': self.workflow_status.value,
            'agent_order': self.agent_order,
            'executions': {name: exec.status.value for name, exec in self.executions.items()},
            'start_time': self.start_time,
            'current_time': time.time()
        }
