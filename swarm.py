"""Agent-maxing: Ultra-lightweight 5-Agent Swarm for real human web voices."""
from __future__ import annotations
import asyncio, base64, html as html_lib, json, os, re, time
from dataclasses import asdict, dataclass
from typing import Any
import httpx

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

FIRECRAWL_KEY = os.getenv("FIRECRAWL_API_KEY", "")
LLM_KEY = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY", "")
LLM_BASE = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
HCTI_UID = os.getenv("HCTI_USER_ID", "")
HCTI_KEY = os.getenv("HCTI_API_KEY", "")
SEO_WORDS = ("top 10", "top 20", "best places to visit in", "ultimate guide", "sponsored", "tripadvisor")


@dataclass
class VoiceItem:
    platform: str  # reddit | youtube | instagram | x
    title: str
    quote: str
    url: str
    author: str = ""
    score: float = 0.0
    reason: str = ""
    rank: int = 0


async def _llm_json(system: str, user: str) -> dict[str, Any] | None:
    if not LLM_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=18) as c:
            r = await c.post(
                f"{LLM_BASE}/chat/completions",
                headers={"Authorization": f"Bearer {LLM_KEY}"},
                json={
                    "model": LLM_MODEL,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    "temperature": 0.2,
                },
            )
            r.raise_for_status()
            return json.loads(r.json()["choices"][0]["message"]["content"])
    except Exception:
        return None


async def _firecrawl_search(client: httpx.AsyncClient, query: str, limit: int = 5) -> list[dict]:
    if not FIRECRAWL_KEY:
        return []
    try:
        r = await client.post(
            "https://api.firecrawl.dev/v1/search",
            headers={"Authorization": f"Bearer {FIRECRAWL_KEY}"},
            json={"query": query, "limit": limit},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json().get("data", [])
        return data.get("web", []) if isinstance(data, dict) else data
    except Exception:
        return []


# Agent 1: Planner — expands a plain user query into platform-native human-voice queries
async def planner_agent(query: str) -> tuple[dict[str, str], dict]:
    t0 = time.perf_counter()
    llm_plan = await _llm_json(
        'Return JSON {"reddit","youtube","instagram","x"} with short search queries targeting real human discussions, not SEO listicles.',
        f"User query: {query}",
    )
    plan = {
        "reddit": (llm_plan or {}).get("reddit") or f"site:reddit.com {query} honest OR underrated OR local",
        "youtube": (llm_plan or {}).get("youtube") or f"site:youtube.com {query} local guide OR honest review",
        "instagram": (llm_plan or {}).get("instagram") or f"site:instagram.com/reel {query}",
        "x": (llm_plan or {}).get("x") or f"(site:x.com OR site:twitter.com) {query} hidden gems OR thread",
    }
    return plan, {"agent": "Planner", "status": "done", "found": len(plan), "ms": int((time.perf_counter() - t0) * 1000)}


# Agent 2: Reddit Scout — hunts authentic Reddit threads & comments (Firecrawl + public JSON fallback)
async def reddit_scout_agent(client: httpx.AsyncClient, raw_query: str, planned_q: str) -> tuple[list[VoiceItem], dict]:
    t0 = time.perf_counter()
    items: list[VoiceItem] = []
    for row in await _firecrawl_search(client, planned_q, limit=6):
        url = row.get("url", "")
        if "reddit.com" not in url:
            continue
        sub = m.group(1) if (m := re.search(r"reddit\.com/(r/[^/]+)", url)) else "reddit"
        items.append(VoiceItem("reddit", row.get("title", ""), (row.get("description") or row.get("title") or "").strip(), url, author=sub))

    if not items:
        try:
            r = await client.get(
                "https://www.reddit.com/search.json",
                params={"q": raw_query, "sort": "relevance", "limit": 8},
                headers={"User-Agent": "AgentMaxingSwarm/1.0"},
                timeout=12,
            )
            for child in r.json().get("data", {}).get("children", []):
                d = child.get("data", {})
                text = (d.get("selftext") or d.get("title") or "").strip().replace("\n", " ")[:240]
                if text:
                    items.append(VoiceItem(
                        platform="reddit",
                        title=d.get("title", ""),
                        quote=text,
                        url=f"https://www.reddit.com{d.get('permalink', '')}",
                        author=f"r/{d.get('subreddit', 'reddit')} · {d.get('score', 0)} pts",
                        score=min(d.get("score", 0) / 500, 1.5),
                    ))
        except Exception:
            pass
    return items, {"agent": "Reddit Scout", "status": "done", "found": len(items), "ms": int((time.perf_counter() - t0) * 1000)}


# Agent 3: Video & Reels Scout — finds YouTube & Instagram creator walkthroughs
async def video_scout_agent(client: httpx.AsyncClient, yt_q: str, ig_q: str) -> tuple[list[VoiceItem], dict]:
    t0 = time.perf_counter()
    yt_rows, ig_rows = await asyncio.gather(
        _firecrawl_search(client, yt_q, limit=4),
        _firecrawl_search(client, ig_q, limit=4),
    )
    items: list[VoiceItem] = []
    for row in yt_rows:
        url = row.get("url", "")
        if "youtube.com" in url or "youtu.be" in url:
            items.append(VoiceItem("youtube", row.get("title", ""), (row.get("description") or row.get("title") or "").strip(), url, author="YouTube"))
    for row in ig_rows:
        url = row.get("url", "")
        if "instagram.com" in url:
            items.append(VoiceItem("instagram", row.get("title", ""), (row.get("description") or row.get("title") or "").strip(), url, author="Instagram Reel"))
    return items, {"agent": "Video & Reels Scout", "status": "done", "found": len(items), "ms": int((time.perf_counter() - t0) * 1000)}


# Agent 4: Social Pulse Scout — surfaces candid X / Twitter posts and threads
async def social_scout_agent(client: httpx.AsyncClient, x_q: str) -> tuple[list[VoiceItem], dict]:
    t0 = time.perf_counter()
    items: list[VoiceItem] = []
    for row in await _firecrawl_search(client, x_q, limit=5):
        url = row.get("url", "")
        if "x.com" in url or "twitter.com" in url:
            handle = f"@{m.group(1)}" if (m := re.search(r"(?:x|twitter)\.com/([^/?]+)", url)) else "X"
            items.append(VoiceItem("x", row.get("title", ""), (row.get("description") or row.get("title") or "").strip(), url, author=handle))
    return items, {"agent": "Social Pulse (X)", "status": "done", "found": len(items), "ms": int((time.perf_counter() - t0) * 1000)}


# Agent 5: Judge & Ranker — deduplicates, downranks SEO spam, and picks the best real voices
async def judge_agent(query: str, pool: list[VoiceItem]) -> tuple[list[VoiceItem], str, dict]:
    t0 = time.perf_counter()
    seen, uniq = set(), []
    for item in pool:
        if item.url and item.url not in seen:
            seen.add(item.url)
            uniq.append(item)

    weights = {"reddit": 3.0, "x": 2.2, "youtube": 1.8, "instagram": 1.6}
    for it in uniq:
        low = f"{it.title} {it.quote}".lower()
        seo_penalty = sum(1.1 for w in SEO_WORDS if w in low)
        human_bonus = 0.8 if any(k in low for k in ("i ", "my ", "local", "underrated", "walk", "honest", "try ")) else 0.0
        it.score = round(weights.get(it.platform, 1.0) + it.score + human_bonus + min(len(it.quote) / 140, 1.0) - seo_penalty, 2)
        it.reason = (
            "Real community thread prioritized over SEO lists" if it.platform == "reddit"
            else "Direct creator walkthrough / visual reel" if it.platform in ("youtube", "instagram")
            else "Candid short-form human post"
        )

    summary = f'Swarm ranked {len(uniq)} real voices for "{query}" — prioritizing candid Reddit discussions first, then X, YouTube & Instagram.'

    if uniq and LLM_KEY:
        compact = [{"i": i, "p": x.platform, "t": x.title[:100], "q": x.quote[:180]} for i, x in enumerate(uniq[:15])]
        verdict = await _llm_json(
            'Rank by authentic human usefulness (Reddit/first-hand first). Return JSON {"summary": string, "picks": [{"i": int, "score": number, "reason": string}]}',
            f"Query: {query}\nCandidates: {json.dumps(compact)}",
        )
        if verdict and isinstance(verdict.get("picks"), list):
            summary = verdict.get("summary", summary)
            for p in verdict["picks"]:
                idx = p.get("i")
                if isinstance(idx, int) and 0 <= idx < len(uniq):
                    uniq[idx].score = float(p.get("score", uniq[idx].score))
                    uniq[idx].reason = str(p.get("reason", uniq[idx].reason))

    uniq.sort(key=lambda x: x.score, reverse=True)
    for rank, it in enumerate(uniq, 1):
        it.rank = rank
    return uniq, summary, {"agent": "Judge & Ranker", "status": "done", "found": len(uniq), "ms": int((time.perf_counter() - t0) * 1000)}


async def run_swarm(query: str) -> dict[str, Any]:
    plan, t_plan = await planner_agent(query)
    async with httpx.AsyncClient() as client:
        (r_items, t_r), (v_items, t_v), (x_items, t_x) = await asyncio.gather(
            reddit_scout_agent(client, query, plan["reddit"]),
            video_scout_agent(client, plan["youtube"], plan["instagram"]),
            social_scout_agent(client, plan["x"]),
        )
    ranked, summary, t_judge = await judge_agent(query, r_items + v_items + x_items)
    return {
        "query": query,
        "summary": summary,
        "plan": plan,
        "agents": [t_plan, t_r, t_v, t_x, t_judge],
        "results": [asdict(x) for x in ranked],
    }


async def render_quote_card(quote: str, author: str, platform: str, query: str) -> dict[str, Any]:
    """Generate a shareable quote card PNG via htmlcsstoimage.com (HCTI API)."""
    q_esc, a_esc = html_lib.escape(quote[:260]), html_lib.escape(author)
    p_esc, k_esc = html_lib.escape(platform.upper()), html_lib.escape(query[:60])
    markup = (
        f'<div class="card"><div class="pill">{p_esc} · {k_esc}</div>'
        f'<blockquote>“{q_esc}”</blockquote><div class="meta">— {a_esc} · Agent-maxing</div></div>'
    )
    css = (
        "body{margin:0;background:#faf9f5;font-family:Georgia,serif;color:#141413;padding:36px;width:820px;}"
        ".card{background:#fff;border:1px solid #e3e0d5;border-radius:14px;padding:32px;}"
        ".pill{display:inline-block;font:500 12px/1 sans-serif;color:#05825a;background:#f0eee6;padding:6px 12px;border-radius:999px;margin-bottom:18px;}"
        "blockquote{margin:0 0 18px;font-size:26px;line-height:1.35;}"
        ".meta{font:400 14px/1 sans-serif;color:#5e5d59;}"
    )
    if not (HCTI_UID and HCTI_KEY):
        return {"url": None, "html": markup, "note": "Add HCTI_USER_ID & HCTI_API_KEY in .env to render a hosted PNG via htmlcsstoimage.com."}
    token = base64.b64encode(f"{HCTI_UID}:{HCTI_KEY}".encode()).decode()
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post("https://hcti.io/v1/image", headers={"Authorization": f"Basic {token}"}, json={"html": markup, "css": css})
        r.raise_for_status()
        return r.json()
