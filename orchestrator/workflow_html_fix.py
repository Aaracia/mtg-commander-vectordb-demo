def _generate_html_deck(self, deck: Dict[str, Any], metadata: Dict[str, Any]) -> str:
    """Generate HTML representation of the deck with card images"""
    
    html_content = []
    
    # HTML header with simplified structure
    html_content.append("""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MTG Commander Deck</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background: #1a1a2e; color: #fff; }
        .container { max-width: 1200px; margin: 0 auto; padding: 20px; background: #16213e; border-radius: 10px; }
        .header { text-align: center; margin-bottom: 30px; }
        .metadata { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-bottom: 30px; }
        .commander-section { margin: 30px 0; text-align: center; }
        .section { margin: 30px 0; }
        .section h2 { color: #ffd700; border-bottom: 2px solid #ffd700; padding-bottom: 10px; }
        .section h3 { color: #87ceeb; margin-top: 25px; }
        .cards-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 20px; margin: 20px 0; }
        .card-item { background: rgba(255, 255, 255, 0.05); border-radius: 10px; padding: 15px; text-align: center; }
        .card-name { font-weight: bold; color: #ffd700; margin-bottom: 5px; }
        .card-cost { color: #87ceeb; font-size: 0.9em; }
        .card-type { color: #ccc; font-size: 0.8em; margin-top: 5px; }
        .card-image { width: 200px; height: 280px; object-fit: cover; border-radius: 10px; margin-bottom: 10px; }
        .card-placeholder { width: 200px; height: 280px; background: rgba(255, 255, 255, 0.1); border: 2px dashed #ccc; border-radius: 10px; display: flex; align-items: center; justify-content: center; text-align: center; margin-bottom: 10px; font-weight: bold; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>MTG Commander Deck</h1>
        </div>""")
    
    # Metadata section
    html_content.append(f"""
        <div class="metadata">
            <div><strong>Commander:</strong> {metadata.get('commander', {}).get('name', 'Unknown')}</div>
            <div><strong>Colors:</strong> {metadata.get('colors', 'Unknown')}</div>
            <div><strong>Strategy:</strong> {metadata.get('strategy', 'Unknown')}</div>
            <div><strong>Total Cards:</strong> {metadata.get('total_cards', 0)}</div>
            <div><strong>Estimated Price:</strong> ${metadata.get('estimated_price', 0)}</div>
        </div>""")
    
    # Commander section
    commander = deck.get('commander')
    if commander and isinstance(commander, dict):
        commander_name = commander.get('name', 'Unknown')
        commander_image_url = self._get_card_image_url(commander_name)
        
        html_content.append(f"""
        <div class="commander-section">
            <h2>Commander</h2>
            <div class="card-item">
                {self._generate_card_image_html(commander, commander_image_url)}
                <div class="card-name">{commander_name}</div>
                <div class="card-cost">{commander.get('mana_cost', '')}</div>
                <div class="card-type">{commander.get('type_line', '')}</div>
            </div>
        </div>""")
    
    # Main deck sections - use package-specific cards
    main_deck = deck.get('main_deck', [])
    packages = deck.get('packages', [])  # Get the actual packages with their cards
    
    html_content.append(f"""
        <div class="section">
            <h2>Main Deck ({len(main_deck)} cards)</h2>""")
    
    if packages:
        # Use actual packages with their specific cards
        for package in packages:
            if isinstance(package, dict) and 'name' in package and 'cards' in package:
                package_name = package['name']
                package_cards = package['cards']
                
                if package_cards:
                    html_content.append(f"""
            <h3>{package_name} ({len(package_cards)} cards)</h3>
            <div class="cards-grid">""")
                    
                    # Show cards from this specific package
                    cards_to_show = package_cards[:min(len(package_cards), 12)]  # Show first 12 cards
                    for card in cards_to_show:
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
                    
                    if len(package_cards) > 12:
                        html_content.append(f"""
                <div class="card-item">
                    <div class="card-placeholder">
                        +{len(package_cards) - 12} more cards
                    </div>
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
        return f'''<img src="{image_url}" alt="{card_name}" class="card-image" 
                       onerror="this.style.display='none'; this.nextElementSibling.style.display='flex';">
                   <div class="card-placeholder" style="display:none;">{card_name}</div>'''
    else:
        return f'<div class="card-placeholder">{card_name}</div>'
