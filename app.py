"""Agent-maxing: Minimal FastAPI server (zero frontend build step)."""
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from swarm import render_quote_card, run_swarm

app = FastAPI(title="Agent-maxing Swarm")
ROOT = Path(__file__).parent


class QueryReq(BaseModel):
    query: str


class CardReq(BaseModel):
    quote: str
    author: str = "Community"
    platform: str = "reddit"
    query: str = ""


@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")


@app.post("/api/swarm")
async def api_swarm(req: QueryReq):
    q = req.query.strip()
    if not q:
        raise HTTPException(400, "Query cannot be empty")
    return await run_swarm(q)


@app.post("/api/card")
async def api_card(req: CardReq):
    return await render_quote_card(req.quote, req.author, req.platform, req.query)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
