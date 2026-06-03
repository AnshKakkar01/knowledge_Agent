# Knowledge Agent — SQL, Web & Memory

A terminal-based research assistant that answers questions by combining conversation memory (RAG), structured SQL data, live web search, and LLM synthesis.

## Domain

**Customers / Orders / Products** — a mock e-commerce shop with 15 customers, ~15 products, ~80 orders, and ~200 order_items rows.

---

## Quick Start

### 1. Clone and install dependencies

```bash
git clone <repo>
cd knowledge_agent
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Set environment variables

```bash
cp .env.example .env
# Edit .env and add your GROQ_API_KEY (free at console.groq.com)
```

**Minimum required:**
```
GROQ_API_KEY=your_key_here
```

Web search uses DuckDuckGo by default (no key required). Optionally add `TAVILY_API_KEY` for better results.

### 3. Seed the database

```bash
python seed.py
```

Output:
```
Seeding database...
  customers: 15 rows
  products: 15 rows
  orders: ~80 rows
  order_items: ~200 rows
Database seeded at: ./db/shop.db
```

### 4. Run the agent

```bash
python main.py
```

---

## Environment Variables

| Variable         | Default                              | Description                        |
|------------------|--------------------------------------|------------------------------------|
| `GROQ_API_KEY`   | —                                    | **Required.** Groq API key         |
| `LLM_BASE_URL`   | `https://api.groq.com/openai/v1`     | OpenAI-compatible API base URL     |
| `LLM_MODEL`      | `llama3-70b-8192`                    | Model name                         |
| `TAVILY_API_KEY` | (empty)                              | Optional Tavily key for web search |
| `DB_PATH`        | `./db/shop.db`                       | SQLite database path               |
| `CHROMA_PATH`    | `./memory/chroma`                    | ChromaDB persistence path          |
| `MAX_AGENT_STEPS`| `8`                                  | Max tool-call iterations per turn  |

---

## Example Questions

### SQL only
```
Which products were most ordered last month?
Show me the top 5 customers by total spend, with their cities.
How many orders are currently pending?
What is the average order value?
List all delivered orders from customers in Mumbai.
```

### SQL + Web
```
Pick our best-selling product — what are recent reviews or news about similar products online?
Who is our top customer by spend, and what recent news exists about their city's e-commerce market?
```

### Web only
```
What are the latest trends in e-commerce in India?
What is the current GST rate on electronics in India?
```

### Memory only
```
What did I ask you earlier about top customers?
Can you remind me what we discussed about pending orders?
```

---

## Running Tests

```bash
pytest tests/ -v
```

---

## Project Structure

```
knowledge_agent/
├── main.py              # REPL entry point
├── agent.py             # LLM agent loop (tool-calling)
├── seed.py              # DB creation and seeding
├── tools/
│   ├── sql_tool.py      # Text-to-SQL + safety guard
│   └── web_tools.py     # web_search + read_url
├── memory/
│   └── memory_store.py  # ChromaDB RAG memory
├── tests/
│   └── test_agent.py    # pytest tests
├── db/                  # SQLite database (created by seed.py)
├── memory/chroma/       # ChromaDB persistence (auto-created)
├── .env.example
├── requirements.txt
├── README.md
├── SCHEMA.md
├── ARCHITECTURE.md
└── DESIGN.md
```
