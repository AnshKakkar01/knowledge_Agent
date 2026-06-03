# Design Decisions

## (a) LLM-Driven Tool Use vs Hard-Coded Pipeline

**LLM-driven tool use** (this implementation) lets the model decide which tools to call and in what order. The application code only dispatches tool calls the model requests — it never hard-codes "if question mentions date → SQL" logic.

*Advantages:*
- Handles novel question types gracefully without code changes. A question like "How does our top customer's city rank for e-commerce adoption nationally?" correctly chains SQL → web_search without any new routing logic.
- The model can skip tools it doesn't need (e.g. answer a pure memory question without touching SQL or the web).
- Easier to add new tools: define the schema, register it, and the model starts using it immediately.

*Tradeoffs:*
- **Non-determinism:** The same question may route differently on different runs or models, making behavior harder to test and debug.
- **Latency:** Multi-step tool chains add round-trip LLM calls. A hard-coded pipeline would be faster for predictable query patterns.
- **Token cost:** Full tool schemas are sent on every call. A hard-coded router pays this cost only at dispatch.
- **Trust:** The model might call unnecessary tools (e.g. web_search when SQL clearly suffices), wasting time and API quota.

In production at scale, a hybrid approach works well: a cheap fast-path classifier routes clearly SQL-only or memory-only questions directly, while the LLM-driven loop handles ambiguous or multi-hop questions.

---

## (b) Two Realistic Failure Modes

### 1. Hallucinated Column or Table Names in Generated SQL

The LLM may generate SQL referencing columns or tables that don't exist (e.g. `SELECT revenue FROM orders` when the column is `total_amount`). This produces a `sqlite3.OperationalError`.

**Mitigations implemented:**
- **Query repair loop:** When `execute_sql` returns an error, the error message and the failing SQL are fed back to the LLM, which attempts a corrected query (max 2 retries per question, tracked via `_sql_retry_count`).
- **Schema in system prompt:** The full schema with exact column names is injected into every LLM call, reducing hallucination frequency.

**Further mitigations (not implemented, would add):**
- Validate that all column references in the generated SQL exist in the schema before executing, using `PRAGMA table_info()`.
- Use few-shot SQL examples in the prompt for the most common query patterns.

### 2. Stale or Misleading Memory Retrieval

ChromaDB returns semantically similar past Q&A pairs, but cosine similarity doesn't guarantee relevance. A past answer about "top customers last month" might be retrieved for "top customers last quarter" and silently inject outdated numbers into the LLM's context.

**Mitigations implemented:**
- Memory is presented to the LLM as *context*, not as a final answer. The LLM is instructed to re-query the database for fresh data rather than trust memory for specific numbers.
- Distance scores are computed and available; very distant results (score > 0.8) could be filtered.

**Further mitigations (not implemented, would add):**
- Store a timestamp with each memory entry and add a recency penalty to the retrieval ranking.
- Prefix memory context with a clear caveat: "This is from a previous conversation and may be outdated. Verify with a fresh database query."
- Allow the user to type `/clear` to reset memory context for a fresh session (implemented in the REPL).

---

## (c) Handling Context That Gets Too Large

When memory retrievals + SQL results + web page content all land in a single prompt, the context window can overflow (Llama 3 70B on Groq has an 8k token limit; GPT-4o has 128k).

**Strategies (in order of preference):**

1. **Truncate tool results at the source:** `read_url` caps extracted text at 4,000 characters. `format_result` shows at most 20 rows from SQL results. This is already implemented.

2. **Limit memory retrieval:** Only the top 2–3 most similar memories are retrieved per turn, not the full history.

3. **Summarize long tool outputs:** If a `read_url` result is very long, an intermediate LLM call can summarize it to 200 words before including it in the main context. This adds latency but prevents overflow.

4. **Trim conversation history:** `agent.py` only includes the last 12 messages (6 turns) from `conversation_history`, preventing unbounded growth across a long session.

5. **Model upgrade:** Switching to a model with a larger context window (e.g. GPT-4o at 128k or Gemini 1.5 Pro at 1M) eliminates most overflow issues at the cost of API pricing.

6. **RAG over tool results:** For very large SQL result sets, store results in a temporary vector store and retrieve only the most relevant rows for the final synthesis step (essentially RAG over structured query output).
