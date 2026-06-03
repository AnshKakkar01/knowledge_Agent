"""
tests/test_agent.py — pytest tests for the Knowledge Agent.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
import sqlite3
import tempfile
from unittest.mock import patch, MagicMock

# ---------------------------------------------------------------------------
# Test 1: SQL guard rejects write statements
# ---------------------------------------------------------------------------

from tools.sql_tool import is_write_query, execute_sql

@pytest.mark.parametrize("sql,should_block", [
    ("SELECT * FROM customers",                         False),
    ("select count(*) from orders",                     False),
    ("SELECT name FROM products WHERE unit_price > 100",False),
    ("INSERT INTO customers VALUES (1,'a','b','c','IN','2024-01-01')", True),
    ("UPDATE orders SET status='shipped' WHERE order_id=1",           True),
    ("DELETE FROM order_items WHERE item_id=5",                       True),
    ("DROP TABLE customers",                                          True),
    ("ALTER TABLE orders ADD COLUMN foo TEXT",                        True),
    ("  insert into products values (1,'x','y',9.99,10)",            True),  # leading whitespace
])
def test_sql_guard(sql, should_block):
    assert is_write_query(sql) == should_block, f"Guard mismatch for: {sql}"


# ---------------------------------------------------------------------------
# Test 2: execute_sql on a real in-memory DB
# ---------------------------------------------------------------------------

def _make_test_db(path: str):
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY,
            name TEXT,
            city TEXT
        );
        INSERT INTO customers VALUES (1, 'Alice', 'Mumbai');
        INSERT INTO customers VALUES (2, 'Bob',   'Delhi');
    """)
    conn.close()


def test_execute_sql_returns_rows(tmp_path):
    db_file = str(tmp_path / "test.db")
    _make_test_db(db_file)

    with patch.dict(os.environ, {"DB_PATH": db_file}):
        # Re-import to pick up env var (or pass directly)
        from tools import sql_tool
        old_path = sql_tool.DB_PATH
        sql_tool.DB_PATH = db_file

        result = sql_tool.execute_sql("SELECT * FROM customers ORDER BY customer_id")
        assert result["error"] is None
        assert result["columns"] == ["customer_id", "name", "city"]
        assert len(result["rows"]) == 2
        assert result["rows"][0] == [1, "Alice", "Mumbai"]

        sql_tool.DB_PATH = old_path


def test_execute_sql_blocks_write(tmp_path):
    db_file = str(tmp_path / "test.db")
    _make_test_db(db_file)

    from tools import sql_tool
    old_path = sql_tool.DB_PATH
    sql_tool.DB_PATH = db_file

    result = sql_tool.execute_sql("INSERT INTO customers VALUES (3,'Eve','Pune')")
    assert result["error"] is not None
    assert "BLOCKED" in result["error"]

    sql_tool.DB_PATH = old_path


# ---------------------------------------------------------------------------
# Test 3: Mocked agent tool-calling loop
# ---------------------------------------------------------------------------

def _mock_completion(content=None, tool_calls=None):
    """Build a mock OpenAI ChatCompletion response."""
    msg = MagicMock()
    msg.content = content
    msg.tool_calls = tool_calls or []

    choice = MagicMock()
    choice.message = msg

    resp = MagicMock()
    resp.choices = [choice]
    return resp


def test_agent_loop_no_tools():
    """Agent returns direct answer when model makes no tool calls."""
    from agent import run_agent_turn

    mock_resp = _mock_completion(content="The answer is 42.", tool_calls=[])

    with patch("agent._make_client") as mock_client_fn, \
         patch("agent.retrieve_memory", return_value=[]), \
         patch("agent.save_memory"):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_resp
        mock_client_fn.return_value = mock_client

        result = run_agent_turn("What is the answer?", [])
        assert result["answer"] == "The answer is 42."
        assert result["sql_queries"] == []
        assert result["sources"] == []


def test_agent_loop_with_sql_tool():
    """Agent calls query_database tool, executes SQL, returns final answer."""
    from agent import run_agent_turn

    # First call: model asks to run a SQL tool
    tool_call = MagicMock()
    tool_call.id = "call_001"
    tool_call.function.name = "query_database"
    tool_call.function.arguments = '{"question": "How many customers?", "sql": "SELECT COUNT(*) FROM customers"}'

    first_resp  = _mock_completion(content="", tool_calls=[tool_call])
    second_resp = _mock_completion(content="There are 15 customers.", tool_calls=[])

    with patch("agent._make_client") as mock_client_fn, \
         patch("agent.retrieve_memory", return_value=[]), \
         patch("agent.save_memory"), \
         patch("agent.execute_sql", return_value={"columns": ["COUNT(*)"], "rows": [[15]], "error": None}):
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = [first_resp, second_resp]
        mock_client_fn.return_value = mock_client

        result = run_agent_turn("How many customers do we have?", [])
        assert result["answer"] == "There are 15 customers."
        assert len(result["sql_queries"]) == 1
        assert "SELECT COUNT(*) FROM customers" in result["sql_queries"][0]


# ---------------------------------------------------------------------------
# Test 4: Memory save and retrieve
# ---------------------------------------------------------------------------

def test_memory_save_and_retrieve(tmp_path):
    """
    Save a Q&A pair and retrieve it.
    Uses a simple deterministic embedding function so no model download is needed.
    """
    import chromadb
    from chromadb import EmbeddingFunction, Embeddings
    from memory import memory_store

    class DummyEF(EmbeddingFunction):
        """Deterministic char-frequency embedding — no network required."""
        DIM = 64
        def __call__(self, input):
            results = []
            for text in input:
                vec = [0.0] * self.DIM
                for ch in text:
                    vec[ord(ch) % self.DIM] += 1.0
                norm = sum(x * x for x in vec) ** 0.5 or 1.0
                results.append([x / norm for x in vec])
            return results

    old_path   = memory_store.CHROMA_PATH
    old_client = memory_store._client
    old_col    = memory_store._collection

    chroma_dir = str(tmp_path / "chroma")
    client = chromadb.PersistentClient(path=chroma_dir)
    col    = client.get_or_create_collection(
        name="qa_memory",
        embedding_function=DummyEF(),
        metadata={"hnsw:space": "cosine"},
    )

    memory_store.CHROMA_PATH  = chroma_dir
    memory_store._client      = client
    memory_store._collection  = col

    try:
        memory_store.save_memory(
            "Which products were most ordered last month?",
            "The top product was Sony WH-1000XM5 with 12 orders.",
        )
        results = memory_store.retrieve_memory("top ordered products", n_results=1)
        assert len(results) == 1
        assert "Sony" in results[0]["answer"]
    finally:
        memory_store.CHROMA_PATH  = old_path
        memory_store._client      = old_client
        memory_store._collection  = old_col
