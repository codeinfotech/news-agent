# 📰 News Briefing & Analysis Agent

A **multi-step LLM agent** built with the **Grok API** + **Tavily Search** (tool call).  
Given a news topic, it runs a 5-step chain where each step's output feeds directly into the next.

---

## Chain Overview

```
User Input (topic)
      │
      ▼
┌─────────────────────────────────────────────────────────┐
│ Step 1 — LLM (Grok)   Query Planning                    │
│   IN:  raw topic string                                  │
│   OUT: {topic_summary, search_queries[], briefing_angle} │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│ Step 2 — TOOL (Tavily) Web Search  ← TOOL CALL          │
│   IN:  search_queries[] from Step 1                      │
│   OUT: raw_articles[] (title, url, snippet)              │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│ Step 3 — LLM (Grok)   Fact Extraction                   │
│   IN:  raw_articles[] from Step 2 + topic_summary        │
│   OUT: {key_facts[], key_entities{}, timeline[], data[]} │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│ Step 4 — LLM (Grok)   Sentiment & Bias Analysis         │
│   IN:  key_facts[], key_entities{}, data[] from Step 3   │
│   OUT: {sentiment, bias_signals[], themes[], disputes[]} │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│ Step 5 — LLM (Grok)   Final Briefing Synthesis          │
│   IN:  ALL prior outputs (entire state object)           │
│   OUT: Polished Markdown briefing report                 │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
          output_<topic>_<timestamp>.md    ← final briefing
          output_<topic>_<timestamp>.json  ← full state dump
```

Each step is a **separate function** with explicit inputs and outputs.  
Removing any step breaks the chain — Step 3 cannot run without Step 2's articles; Step 5 needs everything.

---

## 🔑 API Keys — Where to Get Them

### 1. Grok API Key (xAI)
1. Go to **https://console.x.ai/**
2. Sign in with your X (Twitter) account
3. Navigate to **API Keys** in the sidebar
4. Click **Create API Key** → copy it

### 2. Tavily API Key (Free Search Tool)
1. Go to **https://app.tavily.com/**
2. Sign up for a free account (1,000 free searches/month)
3. Your API key is shown on the dashboard immediately → copy it

---

## ⚙️ Installation

```bash
# 1. Clone / unzip the project
cd news_agent

# 2. (Recommended) create a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## 🚀 How to Run

### Option A — Command Line (simplest)

```bash
# Set your API keys as environment variables FIRST:

# Mac / Linux:
export GROK_API_KEY="xai-your-key-here"
export TAVILY_API_KEY="tvly-your-key-here"

# Windows (Command Prompt):
set GROK_API_KEY=xai-your-key-here
set TAVILY_API_KEY=tvly-your-key-here

# Windows (PowerShell):
$env:GROK_API_KEY="xai-your-key-here"
$env:TAVILY_API_KEY="tvly-your-key-here"

# Then run:
python agent.py "India-Pakistan tensions 2025"
python agent.py "OpenAI GPT-5 release"
python agent.py "Tesla stock price drop"
```

The agent prints each step as it runs and saves two files:
- `output_<topic>_<timestamp>.md` — the final briefing (open in any text editor or Markdown viewer)
- `output_<topic>_<timestamp>.json` — the full state with all intermediate outputs

### Option B — Streamlit Web UI (recommended for demo)

```bash
# Set environment variables as above, then:
streamlit run app.py
```

Open **http://localhost:8501** in your browser.  
You can also enter API keys directly in the sidebar instead of setting env vars.

---

## 📁 File Structure

```
news_agent/
├── agent.py          ← main chain (5 step functions + run_agent)
├── app.py            ← Streamlit UI
├── requirements.txt  ← dependencies
└── README.md         ← this file
```

---

## 📥 What Inputs It Expects

A **plain-text topic string** — any news topic you want briefed. Examples:
- `"India-Pakistan ceasefire 2025"`
- `"US Federal Reserve interest rate decision May 2025"`
- `"Apple WWDC 2025 announcements"`
- `"Climate summit COP30"`

The longer and more specific, the better the search results.

---

## 🛡️ Error Handling

- **Tool failure (Step 2):** If Tavily returns no results, the agent raises a clear `RuntimeError` with instructions.
- **JSON parse failure:** `parse_json()` strips markdown fences before parsing; malformed LLM output raises a clear error.
- **Missing API keys:** The agent checks both keys before starting and raises `EnvironmentError` with instructions.
- **Rate limiting:** A 0.5s sleep between Tavily queries avoids hitting rate limits.

---

## 📝 Submitting to GitHub

```bash
# Inside the news_agent folder:
git init
git add .
git commit -m "Multi-step LLM news briefing agent"

# Create a repo on github.com, then:
git remote add origin https://github.com/YOUR_USERNAME/news-agent.git
git branch -M main
git push -u origin main
```

**Important:** Never commit your API keys. They go in environment variables only.  
Add a `.gitignore`:

```
.env
venv/
__pycache__/
output_*.md
output_*.json
```

---

## 💡 Note on LLM Usage During Development

The step structure, prompt design, tool choice (Tavily), and state schema were designed manually.  
Claude (Anthropic) was used to help with boilerplate Python and Streamlit layout code.  
All prompts were iterated manually after testing — initial prompts that returned prose instead of JSON were revised to include explicit "no markdown fences" and schema constraints.
