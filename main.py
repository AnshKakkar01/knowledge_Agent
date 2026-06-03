"""
main.py — terminal REPL for the Knowledge Agent.
Run: python main.py
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.rule import Rule
from rich.text import Text
from rich import print as rprint

from agent import run_agent_turn
from memory.memory_store import save_memory

console = Console()

WELCOME = """[bold cyan]Knowledge Agent[/bold cyan] — SQL · Web · Memory

Type your question and press Enter.
Type [bold]exit[/bold] or [bold]quit[/bold] to leave.
Type [bold]/clear[/bold] to reset conversation history.
"""

def display_step(tool_name: str, args: dict):
    """Pretty-print each tool invocation."""
    if tool_name == "query_database":
        sql = args.get("sql", "")
        console.print(f"\n  [bold yellow]⚙  Tool:[/bold yellow] query_database")
        console.print(f"  [dim]Question:[/dim] {args.get('question', '')}")
        if sql:
            console.print(Syntax(sql, "sql", theme="monokai", line_numbers=False, padding=(0, 2)))
    elif tool_name == "web_search":
        console.print(f"\n  [bold yellow]⚙  Tool:[/bold yellow] web_search")
        console.print(f"  [dim]Query:[/dim] {args.get('query', '')}")
    elif tool_name == "read_url":
        console.print(f"\n  [bold yellow]⚙  Tool:[/bold yellow] read_url")
        console.print(f"  [dim]URL:[/dim] {args.get('url', '')}")
    elif tool_name == "retrieve_memory":
        console.print(f"\n  [bold yellow]⚙  Tool:[/bold yellow] retrieve_memory")
        console.print(f"  [dim]Query:[/dim] {args.get('query', '')}")


def run_repl():
    console.print(Panel(WELCOME, border_style="cyan"))

    # Check DB exists
    db_path = Path(os.getenv("DB_PATH", "./db/shop.db"))
    if not db_path.exists():
        console.print(
            "[bold red]Database not found.[/bold red] Run [cyan]python seed.py[/cyan] first.",
            highlight=False,
        )

    conversation_history = []

    while True:
        try:
            console.print()
            user_input = console.input("[bold green]You:[/bold green] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]Goodbye.[/dim]")
            break

        if not user_input:
            continue

        if user_input.lower() in ("exit", "quit"):
            console.print("[dim]Goodbye.[/dim]")
            break

        if user_input.lower() == "/clear":
            conversation_history = []
            console.print("[dim]Conversation history cleared.[/dim]")
            continue

        console.print(Rule(style="dim"))

        result = run_agent_turn(
            question=user_input,
            conversation_history=conversation_history,
            on_step=display_step,
        )

        answer      = result["answer"]
        sql_queries = result["sql_queries"]
        sources     = result["sources"]

        console.print()
        console.print(Panel(
            Text.from_markup(answer),
            title="[bold cyan]Agent Answer[/bold cyan]",
            border_style="cyan",
        ))

        # Show SQL queries used
        if sql_queries:
            console.print("\n[bold yellow]SQL Queries executed this turn:[/bold yellow]")
            for i, sql in enumerate(sql_queries, 1):
                console.print(f"  Query {i}:")
                console.print(Syntax(sql, "sql", theme="monokai", padding=(0, 4)))

        # Show web sources
        if sources:
            console.print("\n[bold blue]Sources:[/bold blue]")
            for i, s in enumerate(sources, 1):
                title = s.get("title") or s.get("url")
                url   = s.get("url", "")
                console.print(f"  {i}. {title}")
                if url:
                    console.print(f"     [dim]{url}[/dim]")

        # Persist to memory
        save_memory(user_input, answer)

        # Update conversation history
        conversation_history.append({"role": "user",      "content": user_input})
        conversation_history.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    run_repl()
