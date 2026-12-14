"""Interface web pour le générateur de decks MTG Commander (FastAPI)."""
import asyncio
import os
import sys
import json
import time
import datetime
from types import SimpleNamespace
from urllib.parse import quote
from pathlib import Path

# Permettre les imports du projet (le dossier parent)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

HISTORY_DIR = Path(__file__).resolve().parent.parent / "data" / "history"

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from contextlib import asynccontextmanager

from main import MTGCommanderGenerator
from utils.validation import DeckRequest

STRATEGIES = ["control", "aggro", "midrange", "combo", "ramp", "tokens", "voltron", "stax"]
COLORS = [("W", "Blanc", "#f8f6d8"), ("U", "Bleu", "#aae0fa"), ("B", "Noir", "#cbc2bf"),
          ("R", "Rouge", "#f9aa8f"), ("G", "Vert", "#9bd3ae")]

_generator = None
_lock = asyncio.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _generator
    _generator = MTGCommanderGenerator("config/config.yaml")
    ok = await _generator.initialize()
    if not ok:
        print("[web] Échec d'initialisation du générateur")
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    yield
    if _generator:
        await _generator.cleanup()


app = FastAPI(title="MTG Commander Deck Generator", lifespan=lifespan)


def save_history(rec: dict):
    try:
        (HISTORY_DIR / f"{rec['id']}.json").write_text(
            json.dumps(rec, default=str, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        print("[web] save_history:", e)


def load_history() -> list:
    recs = []
    for f in HISTORY_DIR.glob("*.json"):
        try:
            recs.append(json.loads(f.read_text(encoding="utf-8")))
        except Exception:
            pass
    recs.sort(key=lambda r: r.get("created", ""), reverse=True)
    return recs


def scryfall_img(name: str) -> str:
    front = name.split("//")[0].strip()
    return f"https://api.scryfall.com/cards/named?exact={quote(front)}&format=image&version=normal"


def mana_pips(colors: str) -> str:
    cmap = {c[0]: c[2] for c in COLORS}
    out = []
    for c in (colors or ""):
        if c in cmap:
            out.append(f'<span class="pip" style="background:{cmap[c]}" title="{c}">{c}</span>')
    return "".join(out) or '<span class="pip" style="background:#bbb">C</span>'


PAGE_CSS = """
:root{--bg:#0e1116;--card:#161b22;--line:#2a313c;--txt:#e6edf3;--mut:#8b949e;--acc:#58a6ff;--gold:#d4af37}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--txt)}
a{color:var(--acc)}
.wrap{max-width:1200px;margin:0 auto;padding:24px}
header.top{display:flex;align-items:center;gap:14px;border-bottom:1px solid var(--line);padding-bottom:16px;margin-bottom:24px}
header.top h1{font-size:1.3rem;margin:0}
.badge{font-size:.72rem;color:var(--mut);border:1px solid var(--line);border-radius:999px;padding:2px 10px}
.form-card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px}
.row{display:flex;flex-wrap:wrap;gap:18px;margin-bottom:16px}
.field{flex:1;min-width:180px}
label{display:block;font-size:.8rem;color:var(--mut);margin-bottom:6px}
input,select{width:100%;background:#0d1117;border:1px solid var(--line);color:var(--txt);border-radius:8px;padding:9px 10px;font-size:.95rem}
.colors{display:flex;gap:10px;flex-wrap:wrap}
.colorbox{display:flex;align-items:center;gap:7px;background:#0d1117;border:1px solid var(--line);border-radius:8px;padding:8px 12px;cursor:pointer;user-select:none}
.colorbox input{width:auto}
.pip{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;color:#111;font-weight:700;font-size:.72rem;border:1px solid rgba(0,0,0,.25)}
button.go{background:linear-gradient(135deg,#1f6feb,#388bfd);border:none;color:#fff;padding:12px 26px;font-size:1rem;font-weight:600;border-radius:10px;cursor:pointer}
button.go:hover{filter:brightness(1.1)}
.stats{display:flex;flex-wrap:wrap;gap:12px;margin:18px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 16px;min-width:110px}
.stat .k{font-size:.72rem;color:var(--mut)}.stat .v{font-size:1.15rem;font-weight:700}
.cmdr{display:flex;gap:20px;align-items:center;background:var(--card);border:1px solid var(--gold);border-radius:14px;padding:18px;margin-bottom:8px}
.cmdr img{width:170px;border-radius:9px}
.cmdr h2{margin:0 0 6px}
.sec{margin-top:28px}.sec h3{border-left:3px solid var(--acc);padding-left:10px;font-size:1.1rem}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
.ct{background:var(--card);border:1px solid var(--line);border-radius:9px;overflow:hidden;text-align:center}
.ct img{width:100%;display:block;aspect-ratio:488/680;object-fit:cover;background:#0d1117}
.ct .nm{font-size:.74rem;padding:6px 4px;color:var(--mut);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.legal-ok{color:#3fb950}.legal-no{color:#f85149}
#overlay{position:fixed;inset:0;background:rgba(5,8,12,.82);display:none;align-items:center;justify-content:center;flex-direction:column;gap:18px;z-index:9}
.spin{width:52px;height:52px;border:5px solid #243040;border-top-color:var(--acc);border-radius:50%;animation:s 1s linear infinite}
@keyframes s{to{transform:rotate(360deg)}}
"""


def form_page() -> str:
    color_boxes = "".join(
        f'<label class="colorbox"><input type="checkbox" name="colors" value="{c}"'
        f'{" checked" if c in "WU" else ""}> <span class="pip" style="background:{hexc}">{c}</span> {nm}</label>'
        for c, nm, hexc in COLORS)
    strat_opts = "".join(f'<option value="{s}"{" selected" if s=="control" else ""}>{s.title()}</option>' for s in STRATEGIES)
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>MTG Commander Deck Generator</title>
<style>{PAGE_CSS}</style></head><body><div class="wrap">
<header class="top"><h1>🃏 MTG Commander Deck Generator</h1><span class="badge">multi-agents · pgvector · Ollama</span><a class="badge" href="/history" style="margin-left:auto">📜 Historique</a></header>
<form class="form-card" method="post" action="/generate" onsubmit="document.getElementById('overlay').style.display='flex'">
  <div class="field"><label>Couleurs (identité du commandant)</label><div class="colors">{color_boxes}</div></div>
  <div class="row" style="margin-top:16px">
    <div class="field"><label>Stratégie</label><select name="strategy">{strat_opts}</select></div>
    <div class="field"><label>Budget ($)</label><input type="number" name="budget" value="200" min="0"></div>
    <div class="field"><label>Power level (1-10)</label><input type="number" name="power_level" value="7" min="1" max="10"></div>
    <div class="field"><label>Langue</label><select name="language"><option value="fr">Français</option><option value="en">English</option></select></div>
  </div>
  <div class="field"><label>Commandant imposé (optionnel)</label><input type="text" name="commander" placeholder="laisser vide = choisi automatiquement"></div>
  <div style="margin-top:20px"><button class="go" type="submit">⚡ Générer le deck</button></div>
</form>
<p style="color:var(--mut);font-size:.82rem;margin-top:14px">La génération prend ~30-60 s (recherche vectorielle + LLM local).</p>
</div>
<div id="overlay"><div class="spin"></div><div>Génération du deck en cours… (~30-60 s)</div></div>
</body></html>"""


def render_deck(result: dict, req: DeckRequest) -> str:
    cmd = result.get("commander") or {}
    cmd_name = cmd.get("name", "—")
    stats = result.get("stats") or {}
    packages = result.get("packages") or []
    deck = result.get("deck") or {}
    legality = result.get("legality") or {}
    is_legal = legality.get("is_legal", legality.get("legal"))
    total = stats.get("total_cards") or deck.get("total_cards") or 0
    avg_cmc = stats.get("average_cmc") or stats.get("avg_cmc") or "—"

    def card_tile(c):
        nm = c.get("name", "?")
        return (f'<div class="ct"><img loading="lazy" src="{scryfall_img(nm)}" alt="{nm}" '
                f'onerror="this.style.display=\'none\'"><div class="nm" title="{nm}">{nm}</div></div>')

    sections = ""
    for p in packages:
        cards = p.get("cards", [])
        if not cards:
            continue
        tiles = "".join(card_tile(c) for c in cards)
        sections += f'<div class="sec"><h3>{p.get("name","Package")} <span style="color:var(--mut);font-weight:400">({len(cards)})</span></h3><div class="grid">{tiles}</div></div>'

    # Terrains (depuis main_deck)
    lands = [c for c in (deck.get("main_deck") or []) if "land" in (c.get("type_line") or "").lower()]
    if lands:
        tiles = "".join(card_tile(c) for c in lands)
        sections += f'<div class="sec"><h3>Terrains <span style="color:var(--mut);font-weight:400">({len(lands)})</span></h3><div class="grid">{tiles}</div></div>'

    issues = legality.get("issues") or legality.get("errors") or []
    err = [i for i in issues if isinstance(i, dict) and i.get("severity") == "error"]
    if err:
        rows = "".join(f'<li>{i.get("type","?")} — {i.get("message","")}</li>' for i in err[:12])
        issues_html = f'<div style="background:#2d1418;border:1px solid #5a2630;border-radius:10px;padding:12px 16px;margin:8px 0"><b style="color:#f85149">Problèmes de légalité ({len(err)}) :</b><ul style="margin:6px 0 0">{rows}</ul></div>'
    else:
        issues_html = ""
    legal_html = ('<span class="legal-ok">✓ Légal</span>' if is_legal
                  else '<span class="legal-no">✗ Illégal</span>' if is_legal is not None else "—")

    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Deck · {cmd_name}</title>
<style>{PAGE_CSS}</style></head><body><div class="wrap">
<header class="top"><h1>🃏 {cmd_name}</h1><a class="badge" href="/">← nouveau deck</a><a class="badge" href="/history">📜 Historique</a></header>
<div class="cmdr"><img loading="lazy" src="{scryfall_img(cmd_name)}" alt="{cmd_name}" onerror="this.style.display='none'">
  <div><h2>{cmd_name}</h2>
  <div>{mana_pips(result.get('colors') or req.colors)}</div>
  <p style="color:var(--mut);max-width:560px">{cmd.get('oracle_text','') or ''}</p></div></div>
<div class="stats">
  <div class="stat"><div class="k">Cartes</div><div class="v">{total}</div></div>
  <div class="stat"><div class="k">Stratégie</div><div class="v">{(result.get('strategy') or req.strategy).title()}</div></div>
  <div class="stat"><div class="k">CMC moyen</div><div class="v">{avg_cmc}</div></div>
  <div class="stat"><div class="k">Légalité</div><div class="v">{legal_html}</div></div>
</div>
{issues_html}
{sections}
<p style="color:var(--mut);font-size:.8rem;margin-top:30px">Images : Scryfall. Généré par le pipeline multi-agents.</p>
</div></body></html>"""


@app.get("/", response_class=HTMLResponse)
async def index():
    return form_page()


@app.post("/generate", response_class=HTMLResponse)
async def generate(colors: list[str] = Form(default=[]), strategy: str = Form("control"),
                   budget: int = Form(200), power_level: int = Form(7),
                   language: str = Form("fr"), commander: str = Form("")):
    color_str = "".join(colors) or "WU"
    req = DeckRequest(colors=color_str.upper(), strategy=strategy.lower(), budget=budget,
                      language=language, commander=(commander.strip() or None), power_level=power_level)
    async with _lock:
        try:
            result = await _generator.generate_deck(req)
        except Exception as e:
            return HTMLResponse(f"<div style='font-family:sans-serif;padding:40px;color:#f85149'>"
                                f"<h2>Erreur de génération</h2><pre>{e}</pre><a href='/'>← retour</a></div>", status_code=500)
    # Sauvegarde dans l'historique
    deck_id = str(int(time.time() * 1000))
    cmd_name = (result.get("commander") or {}).get("name", "—")
    legal = (result.get("legality") or {}).get("legal")
    save_history({
        "id": deck_id,
        "created": datetime.datetime.now().isoformat(timespec="seconds"),
        "commander": cmd_name,
        "colors": result.get("colors") or req.colors,
        "strategy": result.get("strategy") or req.strategy,
        "total": (result.get("stats") or {}).get("total_cards"),
        "legal": legal,
        "result": result,
    })
    return render_deck(result, req)


@app.get("/history", response_class=HTMLResponse)
async def history():
    recs = load_history()
    if not recs:
        rows = '<p style="color:var(--mut)">Aucun deck généré pour l\'instant.</p>'
    else:
        items = []
        for r in recs:
            legal = r.get("legal")
            badge = ('<span class="legal-ok">✓ Légal</span>' if legal
                     else '<span class="legal-no">✗ Illégal</span>' if legal is not None else "—")
            items.append(
                f'<a class="hist-row" href="/deck/{r.get("id")}">'
                f'<span class="hist-pips">{mana_pips(r.get("colors",""))}</span>'
                f'<span class="hist-name">{r.get("commander","—")}</span>'
                f'<span class="hist-meta">{(r.get("strategy") or "").title()}</span>'
                f'<span class="hist-meta">{r.get("total","?")} cartes</span>'
                f'<span class="hist-meta">{badge}</span>'
                f'<span class="hist-date">{r.get("created","")[:16].replace("T"," ")}</span>'
                f'</a>')
        rows = "".join(items)
    extra = ".hist-row{display:flex;align-items:center;gap:16px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 16px;margin-bottom:8px;text-decoration:none;color:var(--txt)}.hist-row:hover{border-color:var(--acc)}.hist-name{font-weight:600;min-width:220px}.hist-meta{color:var(--mut);font-size:.85rem}.hist-date{margin-left:auto;color:var(--mut);font-size:.8rem}.hist-pips{display:flex;gap:3px}"
    return HTMLResponse(f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Historique des decks</title>
<style>{PAGE_CSS}{extra}</style></head><body><div class="wrap">
<header class="top"><h1>📜 Historique des decks</h1><a class="badge" href="/">← nouveau deck</a></header>
{rows}</div></body></html>""")


@app.get("/deck/{deck_id}", response_class=HTMLResponse)
async def deck_view(deck_id: str):
    f = HISTORY_DIR / f"{deck_id}.json"
    if not f.exists():
        return HTMLResponse("<div style='font-family:sans-serif;padding:40px'>Deck introuvable. "
                            "<a href='/history'>← historique</a></div>", status_code=404)
    try:
        rec = json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:
        return HTMLResponse(f"<div style='padding:40px'>Lecture impossible: {e}</div>", status_code=500)
    req = SimpleNamespace(colors=rec.get("colors", ""), strategy=rec.get("strategy", ""))
    return render_deck(rec.get("result", {}), req)
