# Architecture

## High-Level Flow

```
User (terminal)
     │
     ▼
┌─────────────────────────────────────────────────────────┐
│  main.py  (REPL)                                        │
│  • Reads user input                                     │
│  • Calls run_agent_turn()                               │
│  • Displays tool steps, final answer, SQL, sources      │
│  • Calls save_memory() after each successful turn       │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│  agent.py  (Tool-Calling Agent Loop)                    │
│                                                         │
│  1. Auto-retrieve top-2 memories for context            │
│  2. Build messages: system + memory context + history   │
│  3. POST to LLM (Groq / OpenAI-compatible API)          │
│     with 4 tool definitions                             │
│                                                         │
│  ┌──────────────────────────────────────────────────┐   │
│  │  Loop (max MAX_AGENT_STEPS iterations):          │   │
│  │                                                  │   │
│  │  LLM response                                    │   │
│  │    │                                             │   │
│  │    ├─ tool_calls present? ──Yes──► execute tools │   │
│  │    │                               append results│   │
│  │    │                               continue loop │   │
│  │    └─ No tool_calls ──────────────► FINAL ANSWER │   │
│  └──────────────────────────────────────────────────┘   │
└───────────────────────┬─────────────────────────────────┘
                        │
          ┌─────────────┼──────────────┬──────────────────┐
          ▼             ▼              ▼                   ▼
  ┌──────────────┐ ┌──────────┐ ┌──────────────┐ ┌──────────────┐
  │memory_store  │ │sql_tool  │ │web_tools     │ │web_tools     │
  │(ChromaDB)    │ │(SQLite)  │ │web_search()  │ │read_url()    │
  │              │ │          │ │DuckDuckGo /  │ │BeautifulSoup │
  │retrieve_     │ │ NL→SQL   │ │Tavily        │ │text extract  │
  │memory()      │ │ + guard  │ │              │ │              │
  │save_memory() │ │ + repair │ │              │ │              │
  └──────────────┘ └──────────┘ └──────────────┘ └──────────────┘
```

---

## Component Responsibilities

| Component | File | Role |
|---|---|---|
| **REPL** | `main.py` | User I/O, display, memory persistence trigger |
| **Agent Loop** | `agent.py` | Orchestrates LLM ↔ tool calls; decides nothing itself |
| **SQL Tool** | `tools/sql_tool.py` | Validates + executes SELECT; blocks writes |
| **Web Tools** | `tools/web_tools.py` | Search (DDG/Tavily) + HTML text extraction |
| **Memory Store** | `memory/memory_store.py` | ChromaDB vector store; save + retrieve Q&A |
| **Seed Script** | `seed.py` | One-time DB creation and population |

---

## Who Controls the Next Step?

**The LLM (model) decides what to do next** — not the application code.

`agent.py` never hard-codes "if question mentions product, call SQL tool". Instead, it sends the user's question plus all four tool schemas to the model and lets it choose:

- Call one tool, multiple tools, or no tools
- Chain tools (e.g. SQL → web_search → read_url in sequence)
- Return a direct answer without any tool use

The application code only:
1. Formats and dispatches whichever tool calls the model requested
2. Appends tool results to the message history
3. Feeds the updated history back to the model
4. Stops when the model produces a response with no tool calls (or hits `MAX_AGENT_STEPS`)

This is a standard **ReAct-style** agentic loop implemented in plain Python without any agent framework.

---

## Memory Flow

- **Retrieval** happens automatically at the start of every turn (top-2 semantic matches via cosine similarity in ChromaDB).
- The model can also explicitly call `retrieve_memory` mid-turn if it needs more past context.
- **Saving** happens in `main.py` after the agent returns a successful answer — not inside the agent loop — so partial/failed turns are not persisted.

---

## Data Flow for a Mixed Query (SQL + Web)

```
User: "What's our best-selling product? Find recent news about it online."

1. Memory retrieve → no relevant prior context
2. LLM → calls query_database (SQL: SELECT product, COUNT orders GROUP BY …)
3. Agent executes SQL → returns top product: "Sony WH-1000XM5"
4. LLM → calls web_search("Sony WH-1000XM5 reviews 2025")
5. Agent executes web_search → returns 5 result snippets
6. LLM → calls read_url(top result URL)
7. Agent fetches page → returns extracted article text
8. LLM → synthesizes SQL data + web content → final answer
9. main.py saves Q&A to ChromaDB memory
```
