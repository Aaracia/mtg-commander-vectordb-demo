"""Internationalization Agent - Formats deck output in multiple languages"""

import asyncio
from typing import Dict, Any, List, Optional
from utils.types import Agent, Message, Result, State
from utils.llm_client import OllamaClient


class I18nAgent(Agent):
    """Agent responsible for formatting deck output in multiple languages"""
    
    def __init__(self, config: Dict[str, Any], db_client, llm_client, logger):
        super().__init__(config, db_client, llm_client, logger)
        self.agent_name = "i18n"
        self.supported_languages = config.get('supported_languages', ['en', 'fr'])
        self.default_language = config.get('default_language', 'en')
        self.mtg_terminology = self._load_mtg_terminology()
    
    async def run(self, input_msg: Message, context: State) -> Result:
        """Format deck output in the requested language"""
        
        try:
            self.logger.info(f"Starting {self.agent_name} agent")
            
            # Extract deck data and target language
            content = input_msg.data if hasattr(input_msg, 'data') and isinstance(input_msg.data, dict) else {}
            deck_data = content.get('deck_data', {})
            target_language = content.get('language', self.default_language)
            
            if target_language not in self.supported_languages:
                target_language = self.default_language
                self.logger.warning(f"Unsupported language requested, using {target_language}")
            
            # Format deck in target language
            formatted_output = await self._format_deck_output(deck_data, target_language)
            
            # Generate exports
            exports = await self._generate_exports(formatted_output, target_language)
            
            result = Result.success({
                'formatted_output': formatted_output,
                'exports': exports,
                'language': target_language,
                'supported_formats': ['json', 'markdown', 'txt'],
                'metadata': {
                    'language_used': target_language,
                    'export_count': len(exports),
                    'processing_time': 0
                }
            })
            
            self.logger.info(f"{self.agent_name} agent completed successfully")
            return result
            
        except Exception as e:
            self.logger.error(f"Error in {self.agent_name} agent: {str(e)}")
            return Result.error(str(e))
    
    async def _format_deck_output(self, deck_data: Dict[str, Any], 
                                language: str) -> Dict[str, Any]:
        """Format deck output in the target language"""
        
        # Get language-specific prompts (simplified approach)
        prompts = {
            'format_header': f"Format the following MTG Commander deck header in {language}:",
            'format_cards': f"Format the following card list in {language}:",
            'format_stats': f"Format the following deck statistics in {language}:"
        }
        
        # Format different sections
        formatted_sections = {}
        
        # Format deck header
        formatted_sections['header'] = await self._format_deck_header(
            deck_data, language, prompts
        )
        
        # Format card lists
        formatted_sections['commander'] = await self._format_commander_section(
            deck_data.get('commander', {}), language
        )
        
        formatted_sections['mainboard'] = await self._format_card_list(
            deck_data.get('mainboard', []), language, 'mainboard'
        )
        
        # Format analysis sections
        if 'rules_analysis' in deck_data:
            formatted_sections['rules'] = await self._format_rules_analysis(
                deck_data['rules_analysis'], language, prompts
            )
        
        if 'stats_analysis' in deck_data:
            formatted_sections['stats'] = await self._format_stats_analysis(
                deck_data['stats_analysis'], language, prompts
            )
        
        if 'legality_check' in deck_data:
            formatted_sections['legality'] = await self._format_legality_check(
                deck_data['legality_check'], language, prompts
            )
        
        # Format recommendations
        if 'recommendations' in deck_data:
            formatted_sections['recommendations'] = await self._format_recommendations(
                deck_data['recommendations'], language, prompts
            )
        
        return formatted_sections
    
    async def _format_deck_header(self, deck_data: Dict[str, Any], 
                                language: str, prompts: Dict[str, str]) -> str:
        """Format deck header with title and basic info"""
        
        commander = deck_data.get('commander', {})
        commander_name = commander.get('name', 'Unknown Commander')
        
        # Get localized strings
        strings = self._get_localized_strings(language)
        
        header_parts = [
            f"# {commander_name} - {strings['commander_deck']}",
            f"**{strings['format']}:** Commander (EDH)",
            f"**{strings['colors']}:** {self._format_colors(commander.get('color_identity', ''), language)}",
            f"**{strings['total_cards']}:** {len(deck_data.get('mainboard', [])) + 1}",
        ]
        
        if 'power_level' in deck_data:
            header_parts.append(f"**{strings['power_level']}:** {deck_data['power_level']}/10")
        
        if 'budget' in deck_data:
            header_parts.append(f"**{strings['estimated_cost']}:** ${deck_data['budget']}")
        
        return '\n'.join(header_parts)
    
    async def _format_commander_section(self, commander: Dict[str, Any], 
                                      language: str) -> str:
        """Format commander section"""
        
        if not commander:
            return ""
        
        strings = self._get_localized_strings(language)
        
        section = [
            f"## {strings['commander']}",
            f"**{commander.get('name', 'Unknown')}** - {commander.get('mana_cost', '')}",
        ]
        
        if 'type_line' in commander:
            section.append(f"*{commander['type_line']}*")
        
        if 'oracle_text' in commander:
            section.append(f"\n{commander['oracle_text']}")
        
        return '\n'.join(section)
    
    async def _format_card_list(self, cards: List[Dict[str, Any]], 
                              language: str, section_name: str) -> str:
        """Format a list of cards by category"""
        
        if not cards:
            return ""
        
        strings = self._get_localized_strings(language)
        
        # Group cards by type
        card_groups = self._group_cards_by_type(cards)
        
        sections = []
        
        for card_type, card_list in card_groups.items():
            if not card_list:
                continue
            
            # Translate card type
            translated_type = self._translate_card_type(card_type, language)
            sections.append(f"### {translated_type} ({len(card_list)})")
            
            # Sort cards by CMC, then name
            sorted_cards = sorted(card_list, key=lambda x: (x.get('cmc', 0), x.get('name', '')))
            
            for card in sorted_cards:
                card_line = f"- **{card.get('name', 'Unknown')}**"
                if 'mana_cost' in card:
                    card_line += f" - {card['mana_cost']}"
                sections.append(card_line)
            
            sections.append("")  # Empty line between groups
        
        return '\n'.join(sections)
    
    async def _format_rules_analysis(self, rules_data: Dict[str, Any], 
                                   language: str, prompts: Dict[str, str]) -> str:
        """Format rules analysis section"""
        
        strings = self._get_localized_strings(language)
        
        sections = [f"## {strings['rules_analysis']}"]
        
        if 'interactions' in rules_data:
            sections.append(f"### {strings['key_interactions']}")
            for interaction in rules_data['interactions']:
                sections.append(f"- {interaction}")
            sections.append("")
        
        if 'explanations' in rules_data:
            sections.append(f"### {strings['rules_explanations']}")
            sections.append(rules_data['explanations'])
            sections.append("")
        
        return '\n'.join(sections)
    
    async def _format_stats_analysis(self, stats_data: Dict[str, Any], 
                                   language: str, prompts: Dict[str, str]) -> str:
        """Format statistics analysis section"""
        
        strings = self._get_localized_strings(language)
        
        sections = [f"## {strings['deck_statistics']}"]
        
        # Mana curve
        if 'mana_curve' in stats_data:
            sections.append(f"### {strings['mana_curve']}")
            curve = stats_data['mana_curve']
            sections.append(f"- {strings['average_cmc']}: {curve.get('average_cmc', 0)}")
            sections.append("")
        
        # Power level
        if 'power_level' in stats_data:
            sections.append(f"### {strings['power_level']}")
            sections.append(f"- {strings['estimated_power']}: {stats_data['power_level']}/10")
            sections.append("")
        
        # Synergy analysis
        if 'synergy_score' in stats_data:
            sections.append(f"### {strings['synergy_analysis']}")
            sections.append(f"- {strings['synergy_score']}: {stats_data['synergy_score']}/10")
            sections.append("")
        
        return '\n'.join(sections)
    
    async def _format_legality_check(self, legality_data: Dict[str, Any], 
                                   language: str, prompts: Dict[str, str]) -> str:
        """Format legality check section"""
        
        strings = self._get_localized_strings(language)
        
        sections = [f"## {strings['legality_check']}"]
        
        is_legal = legality_data.get('is_legal', False)
        status = strings['legal'] if is_legal else strings['illegal']
        sections.append(f"**{strings['status']}:** {status}")
        sections.append("")
        
        if 'violations' in legality_data and legality_data['violations']:
            sections.append(f"### {strings['violations']}")
            for violation in legality_data['violations']:
                sections.append(f"- {violation}")
            sections.append("")
        
        return '\n'.join(sections)
    
    async def _format_recommendations(self, recommendations: List[str], 
                                    language: str, prompts: Dict[str, str]) -> str:
        """Format recommendations section"""
        
        strings = self._get_localized_strings(language)
        
        if not recommendations:
            return ""
        
        sections = [f"## {strings['recommendations']}"]
        
        for rec in recommendations:
            sections.append(f"- {rec}")
        
        return '\n'.join(sections)
    
    async def _generate_exports(self, formatted_output: Dict[str, Any], 
                              language: str) -> Dict[str, str]:
        """Generate different export formats"""
        
        exports = {}
        
        # Markdown export
        exports['markdown'] = self._generate_markdown_export(formatted_output)
        
        # JSON export
        exports['json'] = self._generate_json_export(formatted_output)
        
        # Plain text export
        exports['txt'] = self._generate_text_export(formatted_output)
        
        return exports
    
    def _generate_markdown_export(self, formatted_output: Dict[str, Any]) -> str:
        """Generate markdown export"""
        
        sections = []
        
        # Add sections in order
        section_order = ['header', 'commander', 'mainboard', 'stats', 'rules', 'legality', 'recommendations']
        
        for section_name in section_order:
            if section_name in formatted_output and formatted_output[section_name]:
                sections.append(formatted_output[section_name])
                sections.append("")  # Empty line between sections
        
        return '\n'.join(sections)
    
    def _generate_json_export(self, formatted_output: Dict[str, Any]) -> str:
        """Generate JSON export"""
        
        import json
        return json.dumps(formatted_output, indent=2, ensure_ascii=False)
    
    def _generate_text_export(self, formatted_output: Dict[str, Any]) -> str:
        """Generate plain text export"""
        
        # Convert markdown to plain text (remove markdown formatting)
        markdown_content = self._generate_markdown_export(formatted_output)
        
        # Simple markdown to text conversion
        text_content = markdown_content
        text_content = text_content.replace('**', '')  # Remove bold
        text_content = text_content.replace('*', '')   # Remove italic
        text_content = text_content.replace('#', '')   # Remove headers
        text_content = text_content.replace('-', '•')  # Convert lists
        
        return text_content
    
    def _group_cards_by_type(self, cards: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """Group cards by their primary type"""
        
        groups = {
            'Creatures': [],
            'Planeswalkers': [],
            'Instants': [],
            'Sorceries': [],
            'Artifacts': [],
            'Enchantments': [],
            'Lands': [],
            'Other': []
        }
        
        for card in cards:
            type_line = card.get('type_line', '')
            
            if 'Creature' in type_line:
                groups['Creatures'].append(card)
            elif 'Planeswalker' in type_line:
                groups['Planeswalkers'].append(card)
            elif 'Instant' in type_line:
                groups['Instants'].append(card)
            elif 'Sorcery' in type_line:
                groups['Sorceries'].append(card)
            elif 'Artifact' in type_line:
                groups['Artifacts'].append(card)
            elif 'Enchantment' in type_line:
                groups['Enchantments'].append(card)
            elif 'Land' in type_line:
                groups['Lands'].append(card)
            else:
                groups['Other'].append(card)
        
        return groups
    
    def _translate_card_type(self, card_type: str, language: str) -> str:
        """Translate card type to target language"""
        
        translations = {
            'en': {
                'Creatures': 'Creatures',
                'Planeswalkers': 'Planeswalkers',
                'Instants': 'Instants',
                'Sorceries': 'Sorceries',
                'Artifacts': 'Artifacts',
                'Enchantments': 'Enchantments',
                'Lands': 'Lands',
                'Other': 'Other'
            },
            'fr': {
                'Creatures': 'Créatures',
                'Planeswalkers': 'Planeswalkers',
                'Instants': 'Éphémères',
                'Sorceries': 'Rituels',
                'Artifacts': 'Artefacts',
                'Enchantments': 'Enchantements',
                'Lands': 'Terrains',
                'Other': 'Autres'
            }
        }
        
        return translations.get(language, translations['en']).get(card_type, card_type)
    
    def _format_colors(self, color_identity: str, language: str) -> str:
        """Format color identity for display"""
        
        color_names = {
            'en': {'W': 'White', 'U': 'Blue', 'B': 'Black', 'R': 'Red', 'G': 'Green'},
            'fr': {'W': 'Blanc', 'U': 'Bleu', 'B': 'Noir', 'R': 'Rouge', 'G': 'Vert'}
        }
        
        if not color_identity:
            return color_names.get(language, color_names['en']).get('Colorless', 'Colorless')
        
        names = color_names.get(language, color_names['en'])
        color_list = [names.get(color, color) for color in color_identity]
        
        return ', '.join(color_list)
    
    def _get_localized_strings(self, language: str) -> Dict[str, str]:
        """Get localized UI strings"""
        
        strings = {
            'en': {
                'commander_deck': 'Commander Deck',
                'format': 'Format',
                'colors': 'Colors',
                'total_cards': 'Total Cards',
                'power_level': 'Power Level',
                'estimated_cost': 'Estimated Cost',
                'commander': 'Commander',
                'rules_analysis': 'Rules Analysis',
                'key_interactions': 'Key Interactions',
                'rules_explanations': 'Rules Explanations',
                'deck_statistics': 'Deck Statistics',
                'mana_curve': 'Mana Curve',
                'average_cmc': 'Average CMC',
                'synergy_analysis': 'Synergy Analysis',
                'synergy_score': 'Synergy Score',
                'estimated_power': 'Estimated Power',
                'legality_check': 'Legality Check',
                'status': 'Status',
                'legal': 'Legal',
                'illegal': 'Illegal',
                'violations': 'Violations',
                'recommendations': 'Recommendations'
            },
            'fr': {
                'commander_deck': 'Deck Commander',
                'format': 'Format',
                'colors': 'Couleurs',
                'total_cards': 'Total Cartes',
                'power_level': 'Niveau de Puissance',
                'estimated_cost': 'Coût Estimé',
                'commander': 'Commandant',
                'rules_analysis': 'Analyse des Règles',
                'key_interactions': 'Interactions Clés',
                'rules_explanations': 'Explications des Règles',
                'deck_statistics': 'Statistiques du Deck',
                'mana_curve': 'Courbe de Mana',
                'average_cmc': 'CMC Moyen',
                'synergy_analysis': 'Analyse de Synergie',
                'synergy_score': 'Score de Synergie',
                'estimated_power': 'Puissance Estimée',
                'legality_check': 'Vérification de Légalité',
                'status': 'Statut',
                'legal': 'Légal',
                'illegal': 'Illégal',
                'violations': 'Violations',
                'recommendations': 'Recommandations'
            }
        }
        
        return strings.get(language, strings['en'])
    
    def _load_mtg_terminology(self) -> Dict[str, Dict[str, str]]:
        """Load MTG-specific terminology translations"""
        
        # This would ideally be loaded from a file or database
        return {
            'en': {
                'commander': 'Commander',
                'edh': 'Elder Dragon Highlander',
                'singleton': 'Singleton',
                'color_identity': 'Color Identity',
                'mana_cost': 'Mana Cost',
                'converted_mana_cost': 'Converted Mana Cost',
                'power_toughness': 'Power/Toughness'
            },
            'fr': {
                'commander': 'Commandant',
                'edh': 'Elder Dragon Highlander',
                'singleton': 'Singleton',
                'color_identity': 'Identité Colorielle',
                'mana_cost': 'Coût de Mana',
                'converted_mana_cost': 'Coût de Mana Converti',
                'power_toughness': 'Force/Endurance'
            }
        }
