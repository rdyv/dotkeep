"""Terminal output. Rich drops colour when output is not a terminal, or NO_COLOR is set."""

from __future__ import annotations

from collections.abc import Callable

from rich.console import Console
from rich.markup import escape
from rich.padding import Padding
from rich.table import Table

console = Console(highlight=False)
errors = Console(stderr=True, highlight=False)

Check = Callable[[bool | None, str, str], None]
MARKS = {True: "[green]✓[/]", False: "[red]✗[/]", None: "[yellow]○[/]"}
STATUS_STYLES = {"M": "yellow", "A": "green", "?": "green", "D": "red", "R": "cyan"}


def step(title: str) -> None:
    console.print(f"[bold blue]●[/] [bold]{escape(title)}[/]")


def show(count: int | str, what: str, note: str = "") -> None:
    """Every step ends with what it recorded, so each sync also reminds you what is backed up."""
    suffix = f" [dim]({escape(note)})[/]" if note else ""
    console.print(f"  [green]{count:>6}[/]  {escape(what)}{suffix}")


def note(message: str) -> None:
    console.print(f"  [yellow]{escape(message)}[/]")


def fail(message: str) -> None:
    errors.print(f"[red]✗[/] {escape(message)}")


def ok(message: str) -> None:
    console.print(f"[green]✓[/] {message}")


def check(state: bool | None, name: str, detail: str) -> None:
    """One doctor line: passed, failed, or None for a warning that does not stop anything."""
    console.print(f"  {MARKS[state]} {escape(name):<18} [dim]{escape(detail)}[/]")


def changes(porcelain: str) -> None:
    """git status --porcelain, coloured by kind of change."""
    for line in porcelain.splitlines():
        code, path = line[:2], line[3:]
        style = STATUS_STYLES.get(code.strip()[:1] or " ", "white")
        console.print(f"  [{style}]{escape(code)}[/] {escape(path)}")


def grid(rows: list[tuple[str, str]], key_style: str = "cyan") -> Padding:
    """Two columns, indented. Keys are plain text, values may hold markup."""
    table = Table.grid(padding=(0, 2))
    table.add_column(style=key_style, no_wrap=True)
    table.add_column()
    for key, value in rows:
        table.add_row(escape(key), value)
    return Padding(table, (0, 0, 0, 2), expand=False)
