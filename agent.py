"""
News Briefing & Analysis Agent
A multi-step LLM agent using Grok API + Tavily web search tool.

Chain:
  Step 1 (LLM)  - Decompose topic into targeted search queries
  Step 2 (TOOL) - Fetch real news articles via Tavily Search API
  Step 3 (LLM)  - Extract key facts, events, entities from articles
  Step 4 (LLM)  - Analyze sentiment, bias signals, and thematic clusters
  Step 5 (LLM)  - Synthesize everything into a structured final briefing
"""

import os
import json
import time
import requests
from datetime import datetime
from openai import OpenAI   # Grok is OpenAI-compatible

# ── API clients ─────────────────────────────────────────────────────────────

GROK_API_KEY   = os.environ.get("GROK_API_KEY", "")
TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY", "")
GROK_MODEL     = "grok-3-latest"          # change to grok-2-latest if needed

grok_client = OpenAI(
    api_key=GROK_API_KEY,
    base_url="https://api.x.ai/v1",
)

# ── Helper: call Grok ────────────────────────────────────────────────────────

def call_grok(system_prompt: str, user_prompt: str, step_name: str) -> str:
    """Make a single LLM call to Grok and return the text response."""
    print(f"\n{'='*60}")
    print(f"  LLM CALL — {step_name}")
    print(f"{'='*60}")
    print(f"[system] {system_prompt[:120]}...")
    print(f"[user]   {user_prompt[:200]}...")

    response = grok_client.chat.completions.create(
        model=GROK_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        temperature=0.3,
    )
    result = response.choices[0].message.content.strip()
    print(f"[output] {result[:300]}...")
    return result


# ── Helper: parse JSON safely ────────────────────────────────────────────────

def parse_json(text: str) -> dict | list:
    """Strip markdown fences then parse JSON."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(lines[1:-1])
    return json.loads(cleaned)


# ────────────────────────────────────────────────────────────────────────────
#  STEP 1 — LLM: Decompose topic into search queries
# ────────────────────────────────────────────────────────────────────────────

STEP1_SYSTEM = """You are a research planner for a news briefing system.
Your job is to decompose a user-supplied topic into 3–4 precise web search queries
that together will surface the most relevant, recent news about that topic.

Respond ONLY with a valid JSON object — no prose, no markdown fences.
Schema:
{
  "topic_summary": "<one sentence describing what the topic is about>",
  "queries": ["<query 1>", "<query 2>", "<query 3>", "<optional query 4>"],
  "angle": "<what specific angle or question should the briefing answer?>"
}"""

def step1_plan_queries(state: dict) -> dict:
    """LLM decomposes the user's topic into targeted search queries."""
    user_prompt = f"Topic: {state['user_topic']}"
    raw = call_grok(STEP1_SYSTEM, user_prompt, "Step 1 — Query Planning")

    parsed = parse_json(raw)
    state["topic_summary"]  = parsed["topic_summary"]
    state["search_queries"] = parsed["queries"]
    state["briefing_angle"] = parsed["angle"]

    print(f"\n✓ Step 1 complete — {len(state['search_queries'])} queries planned.")
    return state


# ────────────────────────────────────────────────────────────────────────────
#  STEP 2 — TOOL: Fetch news via Tavily Search API
# ────────────────────────────────────────────────────────────────────────────

def tavily_search(query: str, max_results: int = 5) -> list[dict]:
    """Call the Tavily Search API and return a list of result dicts."""
    url = "https://api.tavily.com/search"
    payload = {
        "api_key": TAVILY_API_KEY,
        "query": query,
        "search_depth": "basic",
        "include_answer": False,
        "include_raw_content": False,
        "max_results": max_results,
        "topic": "news",
    }
    resp = requests.post(url, json=payload, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    return data.get("results", [])


def step2_fetch_news(state: dict) -> dict:
    """TOOL STEP — Run each query against Tavily and collect articles."""
    print(f"\n{'='*60}")
    print(f"  TOOL CALL — Step 2 — Tavily Web Search")
    print(f"{'='*60}")

    all_articles = []
    for query in state["search_queries"]:
        print(f"  Searching: {query}")
        try:
            results = tavily_search(query, max_results=4)
            for r in results:
                all_articles.append({
                    "title":   r.get("title", ""),
                    "url":     r.get("url", ""),
                    "content": r.get("content", "")[:800],  # truncate for context
                    "score":   r.get("score", 0),
                    "query":   query,
                })
            time.sleep(0.5)   # polite rate limiting
        except Exception as e:
            print(f"  ⚠ Search failed for '{query}': {e}")

    # Deduplicate by URL
    seen_urls = set()
    unique_articles = []
    for art in all_articles:
        if art["url"] not in seen_urls:
            seen_urls.add(art["url"])
            unique_articles.append(art)

    state["raw_articles"] = unique_articles
    print(f"\n✓ Step 2 complete — {len(unique_articles)} unique articles fetched.")

    if not unique_articles:
        raise RuntimeError(
            "No articles retrieved. Check TAVILY_API_KEY or try a different topic."
        )
    return state


# ────────────────────────────────────────────────────────────────────────────
#  STEP 3 — LLM: Extract key facts, events, and entities
# ────────────────────────────────────────────────────────────────────────────

STEP3_SYSTEM = """You are a fact extraction engine for a news analysis pipeline.
You receive a batch of raw news article snippets and must extract structured information.

Respond ONLY with a valid JSON object — no prose, no markdown fences.
Schema:
{
  "key_facts": ["<fact 1>", "<fact 2>", ...],
  "key_entities": {
    "people": ["<name>", ...],
    "organizations": ["<org>", ...],
    "locations": ["<place>", ...]
  },
  "timeline": [
    {"date": "<date or 'recent'>", "event": "<what happened>"}
  ],
  "data_points": ["<any numbers, statistics, or quantitative claims>"],
  "source_count": <integer>
}"""

def step3_extract_facts(state: dict) -> dict:
    """LLM extracts structured facts from the raw articles."""
    # Build a compact article dump
    articles_text = ""
    for i, art in enumerate(state["raw_articles"][:12], 1):   # cap at 12
        articles_text += f"\n[Article {i}] {art['title']}\n{art['content']}\n"

    user_prompt = (
        f"Topic: {state['topic_summary']}\n\n"
        f"Articles:\n{articles_text}"
    )
    raw = call_grok(STEP3_SYSTEM, user_prompt, "Step 3 — Fact Extraction")

    parsed = parse_json(raw)
    state["key_facts"]    = parsed.get("key_facts", [])
    state["key_entities"] = parsed.get("key_entities", {})
    state["timeline"]     = parsed.get("timeline", [])
    state["data_points"]  = parsed.get("data_points", [])

    print(f"\n✓ Step 3 complete — {len(state['key_facts'])} facts extracted.")
    return state


# ────────────────────────────────────────────────────────────────────────────
#  STEP 4 — LLM: Analyze sentiment, bias signals, thematic clusters
# ────────────────────────────────────────────────────────────────────────────

STEP4_SYSTEM = """You are a media analyst specializing in bias detection and thematic analysis.
You receive structured facts and entities extracted from a set of news articles.
Your job is to identify: overall sentiment, potential bias signals, and thematic clusters.

Respond ONLY with a valid JSON object — no prose, no markdown fences.
Schema:
{
  "overall_sentiment": "positive | negative | neutral | mixed",
  "sentiment_explanation": "<1–2 sentences>",
  "bias_signals": ["<signal 1>", "<signal 2>", ...],
  "themes": [
    {"theme": "<theme name>", "description": "<what this theme covers>"}
  ],
  "consensus_view": "<what most sources seem to agree on>",
  "disputed_points": ["<point of disagreement 1>", ...]
}"""

def step4_analyze_sentiment_bias(state: dict) -> dict:
    """LLM analyzes sentiment and bias across the extracted facts."""
    user_prompt = (
        f"Topic angle: {state['briefing_angle']}\n\n"
        f"Key facts:\n" + "\n".join(f"- {f}" for f in state["key_facts"]) + "\n\n"
        f"Entities mentioned:\n{json.dumps(state['key_entities'], indent=2)}\n\n"
        f"Data points:\n" + "\n".join(f"- {d}" for d in state["data_points"])
    )
    raw = call_grok(STEP4_SYSTEM, user_prompt, "Step 4 — Sentiment & Bias Analysis")

    parsed = parse_json(raw)
    state["overall_sentiment"]     = parsed.get("overall_sentiment", "unknown")
    state["sentiment_explanation"] = parsed.get("sentiment_explanation", "")
    state["bias_signals"]          = parsed.get("bias_signals", [])
    state["themes"]                = parsed.get("themes", [])
    state["consensus_view"]        = parsed.get("consensus_view", "")
    state["disputed_points"]       = parsed.get("disputed_points", [])

    print(f"\n✓ Step 4 complete — sentiment: {state['overall_sentiment']}, "
          f"{len(state['themes'])} themes identified.")
    return state


# ────────────────────────────────────────────────────────────────────────────
#  STEP 5 — LLM: Synthesize final structured briefing
# ────────────────────────────────────────────────────────────────────────────

STEP5_SYSTEM = """You are a senior intelligence analyst writing a concise news briefing.
You receive a fully analyzed dataset: facts, entities, timeline, sentiment, themes, and bias signals.
Produce a professional, readable briefing in Markdown format.

The briefing MUST include these exact sections (use ## headings):
## Executive Summary
## What Happened (Timeline)
## Key Players
## Thematic Analysis
## Sentiment & Media Framing
## What's Disputed
## Data & Statistics
## Analyst's Bottom Line

Write in clear, objective prose. Each section should be 2–5 sentences or a short list.
Do NOT include any JSON or code blocks in your output."""

def step5_synthesize_briefing(state: dict) -> dict:
    """LLM synthesizes all prior outputs into a polished Markdown briefing."""
    user_prompt = f"""
Topic: {state['user_topic']}
Topic Summary: {state['topic_summary']}
Briefing Angle: {state['briefing_angle']}

Key Facts:
{chr(10).join(f'- {f}' for f in state['key_facts'])}

Timeline:
{chr(10).join(f"- {t['date']}: {t['event']}" for t in state['timeline'])}

Key Entities:
{json.dumps(state['key_entities'], indent=2)}

Data Points:
{chr(10).join(f'- {d}' for d in state['data_points'])}

Overall Sentiment: {state['overall_sentiment']}
Sentiment Explanation: {state['sentiment_explanation']}

Themes:
{chr(10).join(f"- {t['theme']}: {t['description']}" for t in state['themes'])}

Consensus View: {state['consensus_view']}

Disputed Points:
{chr(10).join(f'- {p}' for p in state['disputed_points'])}

Bias Signals Detected:
{chr(10).join(f'- {b}' for b in state['bias_signals'])}

Sources Used: {len(state['raw_articles'])} articles across {len(state['search_queries'])} queries.
"""
    briefing_md = call_grok(STEP5_SYSTEM, user_prompt, "Step 5 — Final Briefing Synthesis")

    state["final_briefing"] = briefing_md
    print(f"\n✓ Step 5 complete — briefing synthesized ({len(briefing_md)} chars).")
    return state


# ────────────────────────────────────────────────────────────────────────────
#  OUTPUT: Save structured results
# ────────────────────────────────────────────────────────────────────────────

def save_outputs(state: dict):
    """Write the final briefing (Markdown) and full state (JSON) to disk."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_topic = "".join(c if c.isalnum() else "_" for c in state["user_topic"])[:40]

    md_path   = f"output_{safe_topic}_{timestamp}.md"
    json_path = f"output_{safe_topic}_{timestamp}.json"

    # Markdown briefing
    header = (
        f"# News Briefing: {state['user_topic']}\n"
        f"*Generated: {datetime.now().strftime('%B %d, %Y %H:%M')}*\n"
        f"*Sources: {len(state['raw_articles'])} articles | "
        f"Queries: {len(state['search_queries'])}*\n\n---\n\n"
    )
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(header + state["final_briefing"])

    # Full state as JSON (minus raw article content to keep it readable)
    export_state = {k: v for k, v in state.items() if k != "raw_articles"}
    export_state["articles_fetched"] = len(state["raw_articles"])
    export_state["article_urls"] = [a["url"] for a in state["raw_articles"]]
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(export_state, f, indent=2, ensure_ascii=False)

    return md_path, json_path


# ────────────────────────────────────────────────────────────────────────────
#  MAIN — run the full chain
# ────────────────────────────────────────────────────────────────────────────

def run_agent(topic: str) -> dict:
    """Execute all five steps in sequence, threading state through each."""
    if not GROK_API_KEY:
        raise EnvironmentError("GROK_API_KEY is not set. See README.")
    if not TAVILY_API_KEY:
        raise EnvironmentError("TAVILY_API_KEY is not set. See README.")

    # Shared state object — each step reads from and writes to this dict
    state: dict = {"user_topic": topic}

    print(f"\n🚀  News Briefing Agent starting for topic: '{topic}'")
    print(f"    {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    state = step1_plan_queries(state)
    state = step2_fetch_news(state)
    state = step3_extract_facts(state)
    state = step4_analyze_sentiment_bias(state)
    state = step5_synthesize_briefing(state)

    md_path, json_path = save_outputs(state)

    print(f"\n{'='*60}")
    print(f"  ✅  Agent complete!")
    print(f"  📄  Briefing  → {md_path}")
    print(f"  🗂   Full state → {json_path}")
    print(f"{'='*60}\n")

    print("\n" + "="*60)
    print(state["final_briefing"])
    print("="*60 + "\n")

    return state


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python agent.py \"<your topic>\"")
        print('Example: python agent.py "India-Pakistan tensions 2025"')
        sys.exit(1)

    topic_input = " ".join(sys.argv[1:])
    run_agent(topic_input)
