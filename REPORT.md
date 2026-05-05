# Written Report: Multi-Step News Briefing & Analysis Agent

---

## 1. Problem Statement

A user types a news topic — "India-Pakistan tensions 2025" — and wants a structured, analyst-quality briefing: what happened, who is involved, what the media sentiment is, and what remains disputed. A single LLM prompt cannot do this well. Asked to "brief me on X," the model draws only on training data, which is stale for current events, and it cannot distinguish what journalists actually reported this week from what it vaguely recalls. Even for topics within its training window, a single prompt conflates research, analysis, and synthesis into one unstructured response, making it hard to audit or trust any specific claim.

Multi-step chaining solves both problems. Step 2 is a real web search — the model never hallucinates articles because it never writes them. Step 3 forces the model into a narrow extraction task (facts only, structured JSON) before it is allowed to interpret. Step 4 performs analysis on verified extracted content, not on the raw LLM prior. Step 5 synthesizes a report from structured, auditable intermediate data. Each step has a tightly constrained job, which reduces the surface area for hallucination and makes each output checkable.

---

## 2. Chain Design

**Step 1 — Query Planning (LLM):** Receives the raw topic string. Produces a JSON object with 3–4 targeted search queries and a stated "briefing angle." This step exists because a naive search query ("India Pakistan") returns generic results. The LLM decomposes the topic into precise queries that surface different facets: diplomatic, military, economic. The angle field guides Step 5's tone.

**Step 2 — Web Search (Tool):** Receives the query list from Step 1. Runs each query against the Tavily Search API and returns up to 16 deduplicated article snippets (title, URL, 800-character content). This step cannot be an LLM call — the model cannot know what was published this week. The tool output is the only source of ground-truth in the chain.

**Step 3 — Fact Extraction (LLM):** Receives the raw article snippets and the topic summary. Produces a structured JSON with key facts, named entities (people, organizations, locations), a timeline, and data points. This step is separate because mixing extraction and interpretation produces worse results on both tasks. Constraining the model to "what is stated in these articles" dramatically reduces confabulation.

**Step 4 — Sentiment & Bias Analysis (LLM):** Receives the structured facts and entities from Step 3 — not the raw articles. Produces overall sentiment, bias signals, thematic clusters, consensus view, and disputed points. Operating on extracted facts rather than raw text forces the model to analyze the verified content rather than re-read and re-interpret noisy snippets.

**Step 5 — Final Briefing (LLM):** Receives the entire accumulated state: queries, facts, entities, timeline, data points, sentiment, themes, bias signals, and disputed points. Produces a Markdown briefing with eight fixed sections. This step cannot run meaningfully without all prior outputs — the timeline comes from Step 3, the sentiment from Step 4, and the sources were retrieved in Step 2.

---

## 3. Tool Integration

The tool is the **Tavily Search API** (https://app.tavily.com), a search service designed for LLM pipelines that returns clean article snippets rather than HTML pages. It was chosen over alternatives (Serper, DuckDuckGo) because it natively supports a `topic: "news"` filter, which biases results toward recent journalism rather than evergreen content.

The tool is called once per search query with `search_depth: "basic"` and `max_results: 4`. Results are deduplicated by URL and truncated to 800 characters per article to stay within the LLM's context window. The tool's output enters the chain as `state["raw_articles"]` — a list of dicts — which Step 3 iterates over to produce its structured extraction. If the tool call fails (network error, bad API key, zero results), a `RuntimeError` is raised immediately with a diagnostic message, preventing the chain from silently hallucinating replacements.

---

## 4. Limitations

The most significant failure mode is **query quality dependence**: if Step 1 generates poor search queries, the entire chain degrades. Tested with the topic "vibes" — the agent produced syntactically valid output but the queries were too vague to return useful articles, and Step 3 extracted trivial facts. The fix would be a validation step that scores query specificity before executing the search, but this was not implemented.

A second limitation is **article snippet truncation**: Tavily snippets are capped at 800 characters, which sometimes cuts off the most relevant part of an article. Full article fetching via web scraping would improve extraction quality but raises rate-limit and parsing complexity that was out of scope.

The chain also **fails silently on obscure topics**. If Tavily returns articles tangentially related to the topic, Step 3 extracts facts from those articles without flagging the mismatch. There is no relevance filter between Step 2 and Step 3.

Finally, **Step 4's bias detection is shallow**: it relies on the LLM's prior knowledge of what constitutes bias signals, which is inconsistent. A proper implementation would compare coverage volume across source types (state media vs. independent press), which would require metadata Tavily does not provide in the free tier.

---

## 5. Reflection

The most important lesson was that **prompt output format determines chain reliability more than prompt content**. Early versions of Steps 3 and 4 asked the model to respond in JSON but did not specify "no markdown fences." The model would wrap JSON in ```json blocks, causing `json.loads()` to fail. Adding the explicit constraint "no markdown fences" and a `parse_json()` helper that strips them reduced parse failures from frequent to rare.

Given more time, the two changes with the highest return would be: (1) replacing the 800-character Tavily snippets with full article text retrieved via a separate `requests.get()` call, which would give Step 3 far more to work with, and (2) adding a Step 0 that validates whether the topic is sufficiently specific before planning queries, preventing the vague-topic failure mode. A confidence score on each extracted fact — whether the LLM found it stated explicitly or inferred it — would also make the final briefing substantially more trustworthy.

---

## Appendix: Prompt Design Explanation

### Step 1 System Prompt — Query Planning

The prompt instructs the model to act as "a research planner for a news briefing system" and specifies the exact JSON schema including field names and types. The `briefing_angle` field was added after initial testing showed that Step 5 produced generic briefings when it had no stated purpose. With the angle field, Step 5 has an explicit framing goal. Early version omitted the schema and received inconsistent field names (`search_terms` vs `queries`) that broke Step 2. Adding the schema reduced this to zero.

### Step 3 System Prompt — Fact Extraction

Instructs the model to act as "a fact extraction engine" — a narrow role that resists the model's tendency to interpret and editorialize. The `timeline` array with `{date, event}` objects was added after version 1 returned a flat list of events without dates, making Step 5's timeline section useless. The phrase "what is stated in these articles" (in the user prompt) was added after discovering the model supplemented missing details from prior knowledge.

### Step 4 System Prompt — Sentiment & Bias Analysis

The critical constraint here is that Step 4 receives **Step 3's output, not the raw articles**. Early architecture fed raw articles directly to Step 4, which caused it to re-interpret rather than analyze — producing sentiment scores that contradicted Step 3's facts. Routing through Step 3's structured output forced Step 4 to operate on verified content.

### Step 5 System Prompt — Final Briefing

The eight required section headings are hardcoded in the system prompt with `## heading` syntax. Without them, version 1 produced a narrative essay with no structure. The instruction "Do NOT include any JSON or code blocks" was added after the model occasionally echoed Step 3/4 JSON into the output. Each section heading maps to a specific field in the state object, making the briefing fully traceable back to intermediate outputs.

---

*Word count (body): ~980 words*
