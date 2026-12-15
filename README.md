# 🃏 MTG Commander Deck Generator

> **ℹ️ About this project**
> This is a **test / learning project** built to explore and understand how to use a **vector database** in practice — here, **PostgreSQL + pgvector** with local embeddings (Ollama). Magic: The Gathering deckbuilding is just the concrete use case used to experiment with embedding generation, similarity search, and retrieval-augmented agents. It is not a finished product.

A local, multi-agent system that builds **legal 100-card Magic: The Gathering Commander (EDH) decks** from a natural-language request. It combines a **PostgreSQL + pgvector** card database, **local LLM inference via Ollama**, EDHREC popularity data, and a set of specialized agents that each handle one part of deckbuilding (commander selection, synergy search, mana base, legality, stats…).

Everything runs **100% locally** — no paid API, no card data leaves your machine.

![Generated deck overview — Thanos, the Mad Titan](docs/screenshots/thanos_overview.png)

---

## ✨ What it does

Give it a color identity and a strategy (or a specific commander), and it returns a complete, **rules-legal** Commander deck:

- **100 cards, singleton**, respecting color identity rule **903.4** (every card's color identity is a *subset* of the commander's — colorless cards always allowed).
- A **balanced mana base** (~36–38 lands) sized to the deck's curve and colors.
- Real **EDHREC staples** first (cards ordered by popularity rank), not random filler.
- Proper category spread: ramp, draw, removal, protection, synergy, utility, lands.
- A clean **HTML export** and a **web UI** with live Scryfall card images.

### Example — Thanos, the Mad Titan (5-color / WUBRG)

A 5-color midrange build. Note the all-colors ramp package and the colorless staples (The One Ring, Skullclamp, Arcane Signet…) correctly included:

![Ramp and removal package](docs/screenshots/thanos_cards.png)

![Protection package](docs/screenshots/thanos_protection.png)

---

## 🧠 Architecture

The orchestrator runs a pipeline of specialized agents, each responsible for one facet of the build:

| Agent | Role |
|-------|------|
| **Commander Search** | Picks a commander from colors/strategy/budget (or uses the one you name), ranked by EDHREC popularity |
| **Synergy Search** | Finds synergistic cards via pgvector embedding similarity + category-aware SQL (ramp, draw, removal, …) |
| **Mana Base** | Computes a balanced land count and color distribution, pads with basics to hit the target |
| **Legality** | Enforces singleton, color identity (903.4) and format legality |
| **Stats** | Analyzes curve, color balance and power level |
| **Rules** | Rules/interaction lookups (RAG over the comprehensive rules) |
| **i18n** | Formats the output in English or French |

Supporting components: **Orchestrator** (workflow), **DatabaseClient** (asyncpg + pgvector), **VectorStore** (embeddings via `nomic-embed-text`), **LLM client** (Ollama), and an **extension system** for custom agents.

---

## 🚀 Quick start (Docker Compose — recommended)

**Prerequisites:** Docker + Docker Compose, and [Ollama](https://ollama.com) running on the host.

1. **Pull the local models**
   ```bash
   ollama pull llama3.2:latest
   ollama pull nomic-embed-text:latest
   ```

2. **Populate the card database** (one-time) using the companion importer
   [`deckbuider_helper`](../deckbuider_helper), which downloads Scryfall bulk data,
   generates 768-dim embeddings and loads them into Postgres/pgvector.

3. **Launch the web interface**
   ```bash
   docker compose up web
   ```
   Then open **http://localhost:8000** — pick colors, a strategy, an optional
   commander, and generate.

The database and Ollama are reached via `host.docker.internal`; the project is
bind-mounted into the container, so edits are hot-reloaded (`uvicorn --reload`).

---

## 🖥️ Web interface

- **Generate** decks from a simple form (colors, strategy, budget, power level, optional commander, language).
- Live **Scryfall images** for every card, grouped by category, with mana pips and legality status.
- **History**: every generated deck is saved to `data/history/` and can be re-opened from the **Historique** view (`/history`) — no regeneration needed.
- **HTML export** of any deck (images lazy-loaded to avoid Scryfall rate limits).

---

## ⌨️ Command line

```bash
# 5-color Thanos midrange deck
python main.py --commander "Thanos, the Mad Titan" --colors WUBRG --strategy midrange

# Let it pick a commander from colors + strategy
python main.py --colors BG --strategy midrange --budget 200

# French output
python main.py --colors WU --strategy control --language fr
```

| Flag | Description |
|------|-------------|
| `--colors` | Color identity, e.g. `WU`, `BGR`, `WUBRG` (required) |
| `--strategy` | `aggro`, `control`, `combo`, `midrange`, … (required) |
| `--commander` | Specific commander name (optional) |
| `--budget` | Budget in USD (default 200) |
| `--power-level` | 1–10 (default 7) |
| `--language` | `en` or `fr` |
| `--output` | Output file prefix |

---

## ♟️ How legality is enforced

- **Color identity (903.4):** card queries use `color_identity <@ ARRAY[...]`
  (subset), so a WU deck can never contain a card with red/green/black in its
  identity — and colorless cards (empty identity) are always eligible.
- **Singleton:** at most one copy of each non-basic card.
- **Staples first:** candidates are ordered by `edhrec_rank ASC NULLS LAST`, so
  the deck is built from cards people actually play.
- **Land balance:** the mana base agent sizes lands to the curve and pads with
  basics across the commander's colors to reach exactly 99 + commander.

---

## 📁 Project structure

```
multi_agents_decks/
├── agents/            # commander_search, synergy_search, mana_base, legality, stats, rules, i18n
├── orchestrator/      # workflow + deck assembly / HTML rendering
├── db/                # asyncpg client, queries, schema helpers
├── web/               # FastAPI web interface (form, results, history)
├── config/            # config.yaml
├── data/
│   ├── exports/       # HTML / JSON / text exports
│   └── history/       # saved generated decks (web history)
├── docs/screenshots/  # README images
├── extensions/        # plugin system
├── main.py            # CLI entrypoint
└── docker-compose.yml # db + importer + web services
```

---

## 🗃️ Database schema (cards)

```sql
CREATE TABLE cards (
    scry_id        UUID PRIMARY KEY,
    name           TEXT,
    type_line      TEXT,
    oracle_text    TEXT,
    mana_cost      TEXT,
    cmc            REAL,
    power          TEXT,
    toughness      TEXT,
    color_identity TEXT[],
    legal_commander TEXT,
    edhrec_rank    INTEGER,
    embedding      vector(768)   -- nomic-embed-text, HNSW index
);
```

---

## 🙏 Acknowledgments

- **Scryfall** for card data and images
- **EDHREC** for popularity and synergy data
- **Ollama** for local LLM + embedding inference
- **pgvector** for vector similarity search

## License

MIT — see `LICENSE`.
