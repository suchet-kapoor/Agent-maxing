# Agent-maxing — Multi-Agent Swarm Architecture

![Agent-maxing Swarm Overview](https://hcti.io/v1/image/01a26c78-837c-74a4-bb2c-4f1ed2d226fa)

*Banner generated with [htmlcsstoimage.com](https://htmlcsstoimage.com/). UI design system inspired by [Anthropic Institute — Your thoughts on AI](https://institute.anthropic.com/your-thoughts-on-ai/). Minimal SVG icons modeled after [everyicon.dev](https://everyicon.dev/).*

## Why This Stack?
- **Zero frontend build step** — single `index.html` (no `node_modules`, no Vite/Webpack).
- **Ultra-lightweight swarm** — pure Python `asyncio.gather` + `FastAPI` + `httpx` (~270 LOC total backend, no heavy agent frameworks).
- **Works even offline / standalone** — open `index.html` directly in a browser (or GitHub Pages) for instant preview + live Reddit search, or run `app.py` for the full 5-agent swarm.

## The 5-Agent Swarm (`swarm.py`)
1. **Planner Agent** — translates plain user queries (e.g. `places in Bangalore`) into platform-native human-voice prompts.
2. **Reddit Scout Agent** — hunts authentic Reddit threads & local comments first (Firecrawl Search + zero-key Reddit JSON fallback).
3. **Video & Reels Scout Agent** — searches YouTube walkthroughs and Instagram reels in parallel via Firecrawl.
4. **Social Pulse Agent (X)** — surfaces candid X / Twitter posts and threads via Firecrawl.
5. **Judge & Ranker Agent** — deduplicates, downranks SEO listicles, scores human authenticity, and picks the best results (uses optional LLM judge or built-in deterministic ranker).

## Run Locally (No Build Required)
```bash
pip install -r requirements.txt
cp .env.example .env   # add FIRECRAWL_API_KEY (optional: LLM_API_KEY, HCTI keys)
python app.py
# Open http://localhost:8000
```
