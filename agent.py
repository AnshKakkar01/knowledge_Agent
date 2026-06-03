"""
agent.py — LLM-driven tool-calling agent loop.

Flow:
  1. Retrieve relevant memory for context.
  2. Call LLM with system prompt + tools schema + user message.
  3. If LLM requests tool calls → execute them, feed results back, repeat.
  4. When LLM returns a plain text response → that's the final answer.
  5. Save Q&A to memory.

The model decides which tools to call (if any) — not hard-coded if/else.
"""

import os
import json
from pyexpat.errors import messages
from xmlrpc import client
from openai import OpenAI

from tools.sql_tool import execute_sql, format_result, SCHEMA_DESCRIPTION, is_write_query
from tools.web_tools import web_search, read_url, format_search_results
from memory.memory_store import retrieve_memory, save_memory, format_memory_context

MAX_STEPS = int(os.getenv("MAX_AGENT_STEPS", "8"))

# ---------------------------------------------------------------------------
# LLM client (OpenAI-compatible)
# ---------------------------------------------------------------------------

def _make_client() -> OpenAI:
    api_key  = os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY", "")
    base_url = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    return OpenAI(api_key=api_key, base_url=base_url)

MODEL = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")

# ---------------------------------------------------------------------------
# Tool definitions (OpenAI tool-calling format)
# ---------------------------------------------------------------------------

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "retrieve_memory",
            "description": (
                "Retrieve relevant past Q&A pairs from memory. "
                "Use when the user references something discussed earlier, "
                "or when prior context might improve the answer."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The search query to find relevant memories."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_database",
            "description": (
                "Query the local SQLite shop database using natural language. "
                "Use for questions about customers, orders, products, revenue, counts, "
                "top items, date ranges, etc. The tool generates and runs a SELECT query."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "Natural language question to answer using the database.",
                    },
                    "sql": {
                        "type": "string",
                        "description": (
                            "The SQL SELECT query to execute. Must be read-only. "
                            "Generate this based on the DB schema provided in your system prompt."
                        ),
                    },
                },
                "required": ["sql"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the web for current or external information. "
                "Use for news, recent events, product reviews, compliance changes, "
                "or anything not in the local database."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The search query."},
                    "num_results": {
                        "type": "integer",
                        "description": "Number of results to return (default 5).",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_url",
            "description": (
                "Fetch and extract the main text content from a web URL. "
                "Use after web_search when you need more detail from a specific page."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "The full URL to read."}
                },
                "required": ["url"],
            },
        },
    },
]

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = f"""You are a knowledgeable research assistant with access to four tools:

1. retrieve_memory   — search past conversation history for relevant context
2. query_database    — run SQL queries on the local shop database (customers, orders, products)
3. web_search        — search the internet for current or external information
4. read_url          — read the full text of a specific web page

== DATABASE SCHEMA ==
{SCHEMA_DESCRIPTION}

== GUIDELINES ==
- Always think about which tool(s) are needed before responding.
- For questions about shop data (customers, orders, revenue, products), use query_database and provide the SQL.
- For general knowledge questions (geography, science, history, etc.) that have nothing to do with the shop, use web_search directly. Do NOT attempt to query the database for general knowledge.
- If query_database returns 0 rows, try broadening the date range and query again. Do NOT fall back to web_search for questions that are clearly about shop data (products, customers, orders).
- If query_database returns results successfully, return the final answer immediately. Do NOT call web_search afterwards.
- For questions about current events, news, product reviews, or external info, use web_search.
- For follow-up questions referencing previous conversation, use retrieve_memory first.
- You may chain multiple tool calls in one turn (e.g. query_database then web_search).
- When using query_database, you must provide the exact SQL query you want to run.
- SQL must be read-only SELECT statements only. Never write INSERT/UPDATE/DELETE/DROP.
- For SQL query repair: if a query returns an error, fix the SQL and try once more (max 2 attempts).
- In your final answer, always summarize the data clearly. If you used web sources, list them.
- Be concise and factual. Do not hallucinate column names or table names not in the schema.
"""

# ---------------------------------------------------------------------------
# Tool execution dispatcher
# ---------------------------------------------------------------------------

# Track SQL queries and web sources used in a turn (for CLI display)
_turn_sql: list[str] = []
_turn_sources: list[dict] = []
_sql_retry_count: dict = {}  # track retries per question


def _execute_tool(name: str, args: dict) -> str:
    global _turn_sql, _turn_sources

    if name == "retrieve_memory":
        memories = retrieve_memory(args["query"])
        if not memories:
            return "No relevant memories found."
        return format_memory_context(memories)

    elif name == "query_database":
        sql = args.get("sql", "").strip()
        question = args.get("question", "")

        if is_write_query(sql):
            return "BLOCKED: Only SELECT queries allowed."

        result = execute_sql(sql)
        _turn_sql.append(sql)

        # Query repair: if error, signal back to LLM with the error
        if result.get("error"):
            key = question[:50]
            _sql_retry_count[key] = _sql_retry_count.get(key, 0) + 1
            if _sql_retry_count[key] <= 2:
                return (
                    f"SQL Error: {result['error']}\n"
                    f"The SQL that failed:\n```sql\n{sql}\n```\n"
                    "Please fix the SQL and call query_database again."
                )
            return f"SQL failed after retries: {result['error']}"

        return f"SQL executed:\n```sql\n{sql}\n```\n\nResults:\n{format_result(result)}"

    elif name == "web_search":
        results = web_search(args["query"], args.get("num_results", 5))
        for r in results:
            if r.get("url"):
                _turn_sources.append({"title": r["title"], "url": r["url"]})
        return format_search_results(results)

    elif name == "read_url":
        result = read_url(args["url"])
        if result.get("error"):
            return f"Error reading URL: {result['error']}"
        # Add as source
        _turn_sources.append({"title": result["title"], "url": args["url"]})
        return f"Content from [{result['title']}]({args['url']}):\n\n{result['text']}"

    return f"Unknown tool: {name}"


# ---------------------------------------------------------------------------
# Main agent turn
# ---------------------------------------------------------------------------

def run_agent_turn(
    question: str,
    conversation_history: list[dict],
    on_step=None,
) -> dict:
    global _turn_sql, _turn_sources, _sql_retry_count
    _turn_sql = []
    _turn_sources = []
    _sql_retry_count = {}

    client = _make_client()

    prior_memories = retrieve_memory(question, n_results=2)
    memory_context = format_memory_context(prior_memories)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    if memory_context:
        messages.append({
            "role": "system",
            "content": f"Relevant context from past conversations:\n{memory_context}",
        })

    messages.extend(conversation_history[-4:])
    messages.append({"role": "user", "content": question})

    # --- Agent loop ---
    for step in range(MAX_STEPS):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
                temperature=0.1,
            )
        except Exception as e:
            if "tool_use_failed" in str(e) or "400" in str(e):
                response = client.chat.completions.create(
                    model=MODEL,
                    messages=messages,
                    temperature=0.1,
                )
            else:
                raise

        msg = response.choices[0].message

        if not msg.tool_calls:
            return {
                "answer":      msg.content or "",
                "sql_queries": _turn_sql,
                "sources":     _turn_sources,
            }

        messages.append({
            "role":       "assistant",
            "content":    msg.content or "",
            "tool_calls": [
                {
                    "id":       tc.id,
                    "type":     "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ],
        })

        for tc in msg.tool_calls:
            tool_name = tc.function.name
            try:
                tool_args = json.loads(tc.function.arguments)
            except json.JSONDecodeError:
                tool_args = {}

            if on_step:
                on_step(tool_name, tool_args)

            tool_result = _execute_tool(tool_name, tool_args)

            messages.append({
                "role":         "tool",
                "tool_call_id": tc.id,
                "content":      tool_result,
            })

    fallback = client.chat.completions.create(
        model=MODEL,
        messages=messages + [
            {"role": "user", "content": "Please provide your final answer now."}
        ],
        temperature=0.1,
    )
    return {
        "answer":      fallback.choices[0].message.content or "Unable to complete.",
        "sql_queries": _turn_sql,
        "sources":     _turn_sources,
    }