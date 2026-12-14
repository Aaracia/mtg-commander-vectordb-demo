"""Stats Agent - Analyzes deck performance metrics and competitive viability"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass
import asyncio
import json
from pathlib import Path

from utils.types import Agent, Message, State, Result
from .metrics import MetricsCalculator


class StatsAgent(Agent):
    """Agent responsible for deck statistics and performance analysis"""
    
    def __init__(self, config: Dict[str, Any], db_client, llm_client, logger):
        super().__init__(config, db_client, llm_client, logger)
        self.metrics_calculator = MetricsCalculator(config, logger)
        
        # Configuration
        self.metrics_to_calculate = config.get('metrics', [
            'mana_curve', 'cmc_distribution', 'card_types', 'synergy_score', 'power_level'
        ])
        self.competitive_db_path = config.get('competitive_db', 'data/competitive_decks.json')
        self.benchmark_percentiles = config.get('benchmark_percentiles', [25, 50, 75, 90])
        
    async def run(self, input_msg: Message, context: State) -> Result:
        """Analyze deck statistics and performance metrics"""
        try:
            self.logger.info("Starting deck statistics analysis")
            
            # Extract deck information
            deck_info = self._extract_deck_info(context)
            
            if not deck_info['cards']:
                return Result.error("No cards found for statistics analysis")
            
            # Calculate all metrics
            metrics = {}
            
            for metric_name in self.metrics_to_calculate:
                try:
                    metric_value = await self._calculate_metric(metric_name, deck_info)
                    metrics[metric_name] = metric_value
                except Exception as e:
                    self.logger.warning(f"Failed to calculate metric {metric_name}: {e}")
                    metrics[metric_name] = None
            
            # Competitive benchmarking
            benchmarks = await self._benchmark_against_competitive_decks(deck_info, metrics)
            
            # Power level assessment
            power_level = await self._assess_power_level(deck_info, metrics)
            
            # Identify bottlenecks and optimization opportunities
            analysis = await self._analyze_deck_performance(deck_info, metrics)
            
            result = {
                'metrics': metrics,
                'benchmarks': benchmarks,
                'power_level': power_level,
                'analysis': analysis,
                'recommendations': await self._generate_recommendations(deck_info, metrics, analysis)
            }
            
            self.logger.info("Deck statistics analysis completed")
            return Result.success(result)
            
        except Exception as e:
            self.logger.error(f"Statistics analysis failed: {e}")
            return Result.error(str(e))
    
    def _extract_deck_info(self, context: State) -> Dict[str, Any]:
        """Extract deck information from context"""
        
        # Get commander
        commander_data = context.get('commander_search', {})
        commander = None
        if commander_data.get('commanders'):
            commander = commander_data['commanders'][0]
        
        # Get all cards
        all_cards = []
        
        # Cards from packages
        packages = context.get('synergy_search', {}).get('packages', [])
        for package in packages:
            if isinstance(package, dict) and 'cards' in package:
                # Filter out None cards and ensure all cards have required fields
                valid_cards = []
                for card in package['cards']:
                    if card is not None and isinstance(card, dict):
                        # Ensure card has basic required fields
                        if 'name' in card:
                            # Set default values for missing fields
                            if 'mana_cost' not in card or card['mana_cost'] is None:
                                card['mana_cost'] = ''
                            if 'cmc' not in card or card['cmc'] is None:
                                card['cmc'] = 0
                            if 'type_line' not in card or card['type_line'] is None:
                                card['type_line'] = 'Unknown'
                            valid_cards.append(card)
                all_cards.extend(valid_cards)
        
        # Mana base cards
        mana_base = context.get('mana_base', {})
        if 'recommended_lands' in mana_base:
            all_cards.extend(mana_base['recommended_lands'])
        if 'recommended_rocks' in mana_base:
            all_cards.extend(mana_base['recommended_rocks'])
        
        return {
            'commander': commander,
            'cards': all_cards,
            'strategy': context.get('strategy', 'unknown'),
            'colors': context.get('colors', ''),
            'budget': context.get('budget'),
            'packages': packages
        }
    
    async def _calculate_metric(self, metric_name: str, deck_info: Dict[str, Any]) -> Any:
        """Calculate a specific metric"""
        
        if metric_name == 'mana_curve':
            return self.metrics_calculator.calculate_mana_curve(deck_info['cards'])
        
        elif metric_name == 'cmc_distribution':
            return self.metrics_calculator.calculate_cmc_distribution(deck_info['cards'])
        
        elif metric_name == 'card_types':
            return self.metrics_calculator.calculate_type_distribution(deck_info['cards'])
        
        elif metric_name == 'synergy_score':
            return self.metrics_calculator.calculate_synergy_score(
                deck_info['cards'], deck_info['commander'], deck_info['packages']
            )
        
        elif metric_name == 'power_level':
            return self.metrics_calculator.estimate_power_level(deck_info)
        
        elif metric_name == 'consistency':
            return self.metrics_calculator.calculate_consistency_score(deck_info['cards'])
        
        elif metric_name == 'interaction_density':
            return self.metrics_calculator.calculate_interaction_density(deck_info['cards'])
        
        else:
            raise ValueError(f"Unknown metric: {metric_name}")
    
    async def _benchmark_against_competitive_decks(self, deck_info: Dict[str, Any], 
                                                 metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Benchmark deck against competitive database"""
        
        try:
            # Load competitive deck database
            competitive_data = await self._load_competitive_database()
            
            if not competitive_data:
                return {'error': 'No competitive data available'}
            
            # Filter by strategy and colors
            relevant_decks = self._filter_competitive_decks(
                competitive_data, deck_info['strategy'], deck_info['colors']
            )
            
            if not relevant_decks:
                return {'error': 'No relevant competitive decks found'}
            
            # Calculate percentiles for each metric
            benchmarks = {}
            
            for metric_name, metric_value in metrics.items():
                if metric_value is not None and isinstance(metric_value, (int, float)):
                    percentiles = self._calculate_percentiles(
                        relevant_decks, metric_name, metric_value
                    )
                    benchmarks[metric_name] = percentiles
            
            return {
                'total_competitive_decks': len(competitive_data),
                'relevant_decks': len(relevant_decks),
                'percentiles': benchmarks
            }
            
        except Exception as e:
            self.logger.warning(f"Competitive benchmarking failed: {e}")
            return {'error': str(e)}
    
    async def _assess_power_level(self, deck_info: Dict[str, Any], 
                                metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Assess deck power level on 1-10 scale"""
        
        # Base power level from metrics
        base_power = 5
        
        # Adjust based on various factors
        adjustments = []
        
        # Commander power level
        if deck_info['commander']:
            commander_rank = deck_info['commander'].get('edhrec_rank', 9999)
            if commander_rank <= 100:
                base_power += 1
                adjustments.append("High-tier commander (+1)")
            elif commander_rank >= 2000:
                base_power -= 1
                adjustments.append("Lower-tier commander (-1)")
        
        # Mana curve efficiency
        avg_cmc = metrics.get('cmc_distribution', {}).get('average', 3.5)
        if avg_cmc <= 2.5:
            base_power += 1
            adjustments.append("Low mana curve (+1)")
        elif avg_cmc >= 4.5:
            base_power -= 1
            adjustments.append("High mana curve (-1)")
        
        # Interaction density
        interaction_score = metrics.get('interaction_density', 0.5)
        if interaction_score >= 0.8:
            base_power += 1
            adjustments.append("High interaction density (+1)")
        elif interaction_score <= 0.3:
            base_power -= 1
            adjustments.append("Low interaction density (-1)")
        
        # Synergy score
        synergy_score = metrics.get('synergy_score', 0.5)
        if synergy_score >= 0.8:
            base_power += 1
            adjustments.append("High synergy (+1)")
        
        # Budget considerations
        if deck_info['budget']:
            if deck_info['budget'] >= 500:
                base_power += 1
                adjustments.append("High budget (+1)")
            elif deck_info['budget'] <= 100:
                base_power -= 1
                adjustments.append("Budget constraints (-1)")
        
        final_power = max(1, min(10, base_power))
        
        return {
            'power_level': final_power,
            'base_power': 5,
            'adjustments': adjustments,
            'confidence': self._calculate_power_level_confidence(metrics)
        }
    
    async def _analyze_deck_performance(self, deck_info: Dict[str, Any], 
                                      metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze deck performance and identify issues"""
        
        analysis = {
            'strengths': [],
            'weaknesses': [],
            'bottlenecks': [],
            'optimization_opportunities': []
        }
        
        # Analyze mana curve
        mana_curve = metrics.get('mana_curve', {})
        if mana_curve:
            curve_analysis = self._analyze_mana_curve(mana_curve)
            analysis['strengths'].extend(curve_analysis.get('strengths', []))
            analysis['weaknesses'].extend(curve_analysis.get('weaknesses', []))
        
        # Analyze card types
        type_dist = metrics.get('card_types', {})
        if type_dist:
            type_analysis = self._analyze_type_distribution(type_dist)
            analysis['strengths'].extend(type_analysis.get('strengths', []))
            analysis['weaknesses'].extend(type_analysis.get('weaknesses', []))
        
        # Analyze synergy
        synergy_score = metrics.get('synergy_score', 0)
        if synergy_score >= 0.7:
            analysis['strengths'].append("High synergy between cards")
        elif synergy_score <= 0.4:
            analysis['weaknesses'].append("Low synergy between cards")
            analysis['optimization_opportunities'].append("Improve card synergies")
        
        return analysis
    
    def _analyze_mana_curve(self, mana_curve: Dict[int, int]) -> Dict[str, List[str]]:
        """Analyze mana curve for strengths and weaknesses"""
        
        analysis = {'strengths': [], 'weaknesses': []}
        
        total_cards = sum(mana_curve.values())
        
        # Check for good early game
        early_game = sum(mana_curve.get(i, 0) for i in range(0, 3))
        if early_game / total_cards >= 0.3:
            analysis['strengths'].append("Good early game presence")
        elif early_game / total_cards <= 0.15:
            analysis['weaknesses'].append("Weak early game")
        
        # Check for top-heavy curve
        late_game = sum(mana_curve.get(i, 0) for i in range(6, 15))
        if late_game / total_cards >= 0.3:
            analysis['weaknesses'].append("Top-heavy mana curve")
        
        return analysis
    
    def _analyze_type_distribution(self, type_dist: Dict[str, int]) -> Dict[str, List[str]]:
        """Analyze card type distribution"""
        
        analysis = {'strengths': [], 'weaknesses': []}
        
        total_nonland = sum(count for card_type, count in type_dist.items() 
                           if card_type.lower() != 'land')
        
        # Check creature density
        creatures = type_dist.get('Creature', 0)
        if creatures / total_nonland >= 0.4:
            analysis['strengths'].append("Good creature density")
        elif creatures / total_nonland <= 0.2:
            analysis['weaknesses'].append("Low creature count")
        
        # Check instant/sorcery balance
        instants = type_dist.get('Instant', 0)
        sorceries = type_dist.get('Sorcery', 0)
        spells = instants + sorceries
        
        if spells / total_nonland >= 0.3:
            analysis['strengths'].append("Good spell density")
        elif spells / total_nonland <= 0.15:
            analysis['weaknesses'].append("Low spell count")
        
        return analysis
    
    async def _generate_recommendations(self, deck_info: Dict[str, Any], 
                                      metrics: Dict[str, Any], 
                                      analysis: Dict[str, Any]) -> List[str]:
        """Generate optimization recommendations"""
        
        recommendations = []
        
        # Mana curve recommendations
        avg_cmc = metrics.get('cmc_distribution', {}).get('average', 3.5)
        if avg_cmc >= 4.0:
            recommendations.append("Consider adding more low-cost cards to improve mana curve")
        
        # Type distribution recommendations
        type_dist = metrics.get('card_types', {})
        if type_dist:
            total_nonland = sum(count for card_type, count in type_dist.items() 
                               if card_type.lower() != 'land')
            
            # Card draw recommendation
            draw_effects = self._count_draw_effects(deck_info['cards'])
            if draw_effects / total_nonland <= 0.1:
                recommendations.append("Add more card draw effects for consistency")
            
            # Removal recommendation
            removal_effects = self._count_removal_effects(deck_info['cards'])
            if removal_effects / total_nonland <= 0.08:
                recommendations.append("Include more removal spells for interaction")
        
        # Power level recommendations
        power_level = metrics.get('power_level', {}).get('power_level', 5)
        if power_level <= 4:
            recommendations.append("Consider upgrading key cards to increase power level")
        elif power_level >= 8:
            recommendations.append("Deck is highly competitive - ensure playgroup compatibility")
        
        # Synergy recommendations
        synergy_score = metrics.get('synergy_score', 0.5)
        if synergy_score <= 0.4:
            recommendations.append("Focus on cards that synergize better with your commander")
        
        return recommendations
    
    def _count_draw_effects(self, cards: List[Dict[str, Any]]) -> int:
        """Count cards with draw effects"""
        draw_keywords = ['draw', 'card advantage', 'cantrip']
        count = 0
        
        for card in cards:
            oracle_text = card.get('oracle_text', '').lower()
            if any(keyword in oracle_text for keyword in draw_keywords):
                count += 1
        
        return count
    
    def _count_removal_effects(self, cards: List[Dict[str, Any]]) -> int:
        """Count cards with removal effects"""
        removal_keywords = ['destroy', 'exile', 'counter', 'bounce', 'return']
        count = 0
        
        for card in cards:
            oracle_text = card.get('oracle_text', '').lower()
            if any(keyword in oracle_text for keyword in removal_keywords):
                count += 1
        
        return count
    
    async def _load_competitive_database(self) -> Optional[List[Dict[str, Any]]]:
        """Load competitive deck database"""
        try:
            db_path = Path(self.competitive_db_path)
            if db_path.exists():
                with open(db_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            self.logger.warning(f"Failed to load competitive database: {e}")
        
        return None
    
    def _filter_competitive_decks(self, competitive_data: List[Dict[str, Any]], 
                                strategy: str, colors: str) -> List[Dict[str, Any]]:
        """Filter competitive decks by strategy and colors"""
        
        filtered = []
        
        for deck in competitive_data:
            # Match strategy
            deck_strategy = deck.get('strategy', '').lower()
            if strategy.lower() in deck_strategy or deck_strategy in strategy.lower():
                # Match colors (subset matching)
                deck_colors = set(deck.get('colors', ''))
                target_colors = set(colors)
                
                if target_colors.issubset(deck_colors) or deck_colors.issubset(target_colors):
                    filtered.append(deck)
        
        return filtered
    
    def _calculate_percentiles(self, decks: List[Dict[str, Any]], 
                             metric_name: str, value: float) -> Dict[str, Any]:
        """Calculate percentiles for a metric"""
        
        values = []
        for deck in decks:
            deck_value = deck.get('metrics', {}).get(metric_name)
            if deck_value is not None:
                values.append(deck_value)
        
        if not values:
            return {'error': 'No data available'}
        
        values.sort()
        n = len(values)
        
        percentiles = {}
        for p in self.benchmark_percentiles:
            index = int(p / 100 * (n - 1))
            percentiles[f'p{p}'] = values[index]
        
        # Calculate where our value ranks
        rank = sum(1 for v in values if v <= value) / n * 100
        
        return {
            'percentiles': percentiles,
            'rank': round(rank, 1),
            'value': value,
            'sample_size': n
        }
    
    def _calculate_power_level_confidence(self, metrics: Dict[str, Any]) -> float:
        """Calculate confidence in power level assessment"""
        
        # Higher confidence with more complete metrics
        available_metrics = sum(1 for v in metrics.values() if v is not None)
        total_metrics = len(self.metrics_to_calculate)
        
        base_confidence = available_metrics / total_metrics
        
        # Adjust based on data quality
        if metrics.get('synergy_score') is not None:
            base_confidence += 0.1
        
        if metrics.get('cmc_distribution') is not None:
            base_confidence += 0.1
        
        return min(1.0, base_confidence)
