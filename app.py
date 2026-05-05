"""
Streamlit interface for the News Briefing Agent.
Run with: streamlit run app.py
"""

import streamlit as st
import json
import traceback
from agent import run_agent

st.set_page_config(
    page_title="News Briefing Agent",
    page_icon="📰",
    layout="wide",
)

st.title("📰 Multi-Step News Briefing Agent")
st.markdown(
    """
    **5-step LLM chain:** Query Planning → Web Search (Tool) → Fact Extraction → Bias Analysis → Synthesis  
    Powered by **Grok API** + **Tavily Search**
    """
)

with st.sidebar:
    st.header("⚙️ Configuration")
    grok_key   = st.text_input("Grok API Key",   type="password", help="Your xAI Grok API key")
    tavily_key = st.text_input("Tavily API Key", type="password", help="Your Tavily Search API key")
    st.markdown("---")
    st.markdown("**Chain Steps:**")
    st.markdown("1. 🧠 LLM — Query Planning")
    st.markdown("2. 🔍 TOOL — Web Search")
    st.markdown("3. 🧩 LLM — Fact Extraction")
    st.markdown("4. 📊 LLM — Bias & Sentiment")
    st.markdown("5. 📝 LLM — Final Briefing")

topic = st.text_input(
    "Enter a news topic",
    placeholder='e.g. "India-Pakistan tensions 2025" or "OpenAI GPT-5 release"',
)

run_btn = st.button("🚀 Generate Briefing", type="primary", disabled=not topic)

if run_btn and topic:
    if not grok_key or not tavily_key:
        st.error("Please enter both API keys in the sidebar.")
        st.stop()

    import os
    os.environ["GROK_API_KEY"]   = grok_key
    os.environ["TAVILY_API_KEY"] = tavily_key

    progress = st.progress(0, text="Starting agent...")
    log_area  = st.expander("📋 Live Chain Log", expanded=True)
    log_lines = []

    try:
        import io, sys

        class StreamCapture(io.StringIO):
            def write(self, s):
                super().write(s)
                if s.strip():
                    log_lines.append(s)
                    with log_area:
                        st.code("".join(log_lines[-40:]), language="text")

        old_stdout = sys.stdout
        sys.stdout = StreamCapture()

        # --- run the chain ---
        progress.progress(10, "Step 1: Planning queries...")
        from agent import step1_plan_queries, step2_fetch_news, step3_extract_facts
        from agent import step4_analyze_sentiment_bias, step5_synthesize_briefing, save_outputs

        state = {"user_topic": topic}
        state = step1_plan_queries(state);  progress.progress(28, "Step 2: Searching the web...")
        state = step2_fetch_news(state);    progress.progress(46, "Step 3: Extracting facts...")
        state = step3_extract_facts(state); progress.progress(64, "Step 4: Analyzing sentiment...")
        state = step4_analyze_sentiment_bias(state); progress.progress(82, "Step 5: Writing briefing...")
        state = step5_synthesize_briefing(state);    progress.progress(96, "Saving outputs...")
        md_path, json_path = save_outputs(state);    progress.progress(100, "Done!")

        sys.stdout = old_stdout

        st.success("✅ Briefing complete!")

        # ── Tabs for results ──
        tab1, tab2, tab3, tab4 = st.tabs(["📄 Briefing", "🗂 Chain State", "📰 Sources", "⬇ Download"])

        with tab1:
            st.markdown(state["final_briefing"])

        with tab2:
            col1, col2 = st.columns(2)
            with col1:
                st.subheader("Search Queries")
                for q in state["search_queries"]:
                    st.markdown(f"- {q}")
                st.subheader("Key Facts")
                for f in state["key_facts"]:
                    st.markdown(f"- {f}")
                st.subheader("Sentiment")
                sentiment_color = {
                    "positive": "🟢", "negative": "🔴",
                    "neutral": "⚪", "mixed": "🟡"
                }.get(state["overall_sentiment"], "⚪")
                st.markdown(f"{sentiment_color} **{state['overall_sentiment'].title()}**")
                st.markdown(state["sentiment_explanation"])
            with col2:
                st.subheader("Themes")
                for t in state["themes"]:
                    st.markdown(f"**{t['theme']}** — {t['description']}")
                st.subheader("Entities")
                st.json(state["key_entities"])
                st.subheader("Bias Signals")
                for b in state["bias_signals"]:
                    st.markdown(f"⚠️ {b}")

        with tab3:
            st.markdown(f"**{len(state['raw_articles'])} articles retrieved**")
            for art in state["raw_articles"]:
                st.markdown(f"- [{art['title']}]({art['url']})")

        with tab4:
            with open(md_path, "r", encoding="utf-8") as f:
                md_content = f.read()
            st.download_button("📥 Download Briefing (.md)", md_content, file_name=md_path, mime="text/markdown")

            export_state = {k: v for k, v in state.items() if k != "raw_articles"}
            st.download_button("📥 Download Full State (.json)", json.dumps(export_state, indent=2),
                               file_name=json_path, mime="application/json")

    except Exception as e:
        sys.stdout = old_stdout
        st.error(f"❌ Agent failed: {e}")
        st.code(traceback.format_exc())
