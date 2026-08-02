import os
import sys
import time as time_module

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from inference import diagnose, reveal_fix, review_code
from languages import LANGUAGE_CONFIG, detect_language
from sandbox import run_code
from storage import get_stats, get_stats_by_language, init_db, log_mistake

IGNORED_DIR_NAMES = {
    "venv", ".venv", "logiclens.venv", "env",
    "__pycache__", ".git", "node_modules",
}

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

console = Console()


def select_language() -> str:
    console.print("\n[bold]Which language would you like to start with?[/bold]")
    return click.prompt(
        "Choose",
        type=click.Choice(list(LANGUAGE_CONFIG.keys())),
        default="python",
    )

class CodeChangeHandler(FileSystemEventHandler):
    def __init__(self, filepath, lang):
        self.filepath = filepath
        self.lang = lang
        self.last_run = 0

    def on_modified(self, event):
        if event.src_path.replace("\\", "/").endswith(self.filepath.replace("\\", "/").split("/")[-1]):
            now = time_module.time()
            if now - self.last_run < 1:
                return
            self.last_run = now
            console.print("\n[bold magenta]File changed — re-running...[/bold magenta]")
            run_saved_file(self.filepath, self.lang)


class ProjectChangeHandler(FileSystemEventHandler):
    """Watches an entire project folder and diagnoses whichever supported file changes."""

    def __init__(self):
        self.last_run = {}

    def on_modified(self, event):
        if event.is_directory:
            return

        path = event.src_path.replace("\\", "/")
        parts = path.split("/")
        if any(part in IGNORED_DIR_NAMES for part in parts):
            return

        lang = detect_language(path)
        if lang is None:
            return

        now = time_module.time()
        if now - self.last_run.get(path, 0) < 1:
            return
        self.last_run[path] = now

        console.print(f"\n[bold magenta]{path} changed — re-running...[/bold magenta]")
        run_saved_file(path, lang)


def run_saved_file(filepath, lang):
    try:
        with open(filepath, "r") as f:
            code = f.read()
    except FileNotFoundError:
        console.print(f"[red]File not found: {filepath}[/red]")
        return

    console.print(f"[bold cyan]Running[/bold cyan] {filepath} as [bold]{lang}[/bold]...")
    result = run_code(filepath, lang)
    console.print(f"Exit code: {result.exit_code} | Duration: {result.duration_ms}ms")

    has_error = result.exit_code != 0 or result.stderr.strip() != ""

    if not has_error:
        console.print(Panel(result.stdout or "(no output)", title="✅ Output", style="green"))
        return

    console.print(Panel(result.stderr or result.stdout, title="❌ Error Output", style="red"))
    console.print("[yellow]Analyzing with local AI model...[/yellow]")
    try:
        diagnosis = diagnose(code=code, stdout=result.stdout, stderr=result.stderr, language=lang)
    except Exception as e:  # noqa: BLE001 - surface any AI/network failure without crashing
        console.print(f"[red]AI analysis failed: {e}[/red]")
        return

    console.print(Panel(
        f"[bold]Mistake:[/bold] {diagnosis.mistake}\n\n"
        f"[bold]Root Cause:[/bold] {diagnosis.root_cause}\n\n"
        f"[bold]Pattern:[/bold] {diagnosis.logic_pattern}\n\n"
        f"[bold cyan]Think about this:[/bold cyan] {diagnosis.hint}",
        title="🧠 Diagnosis",
        style="blue"
    ))

    log_mistake(
        pattern=diagnosis.logic_pattern,
        mistake=diagnosis.mistake,
        root_cause=diagnosis.root_cause,
        hint=diagnosis.hint,
        file_path=filepath,
        language=lang,
    )
    console.print("[dim]Logged to mistake tracker.[/dim]")

def run_one_file(lang: str):
    filepath = click.prompt("Enter file path to run")

    try:
        with open(filepath, "r") as f:
            code = f.read()
    except FileNotFoundError:
        console.print(f"[red]File not found: {filepath}[/red]")
        return

    expected = click.prompt(
        "Expected output (press Enter to skip)", default="", show_default=False
    )

    console.print(f"[bold cyan]Running[/bold cyan] {filepath} as [bold]{lang}[/bold]...")
    result = run_code(filepath, lang)
    console.print(f"Exit code: {result.exit_code} | Duration: {result.duration_ms}ms")

    if result.timed_out:
        console.print(Panel(result.stderr, title="⏱ Timeout", style="red"))

    has_error = result.exit_code != 0 or result.stderr.strip() != ""
    wrong_output = expected.strip() != "" and result.stdout.strip() != expected.strip()

    if not has_error and not wrong_output:
        console.print(Panel(result.stdout or "(no output)", title="✅ Output", style="green"))
        return

    if has_error:
        console.print(Panel(result.stderr or result.stdout, title="❌ Error Output", style="red"))
    else:
        console.print(Panel(
            f"Got:\n{result.stdout}\n\nExpected:\n{expected}",
            title="⚠️ Wrong Output",
            style="yellow"
        ))

    console.print("[yellow]Analyzing with local AI model...[/yellow]")
    try:
        diagnosis = diagnose(
            code=code,
            stdout=result.stdout,
            stderr=result.stderr,
            language=lang,
            expected=expected,
        )
    except Exception as e:  # noqa: BLE001 - surface any AI/network failure without crashing
        console.print(f"[red]AI analysis failed: {e}[/red]")
        console.print("[dim]Is LM Studio server running on localhost:1234?[/dim]")
        return

    console.print(Panel(
        f"[bold]Mistake:[/bold] {diagnosis.mistake}\n\n"
        f"[bold]Root Cause:[/bold] {diagnosis.root_cause}\n\n"
        f"[bold]Pattern:[/bold] {diagnosis.logic_pattern}\n\n"
        f"[bold cyan]Think about this:[/bold cyan] {diagnosis.hint}",
        title="🧠 Diagnosis",
        style="blue"
    ))

    log_mistake(
        pattern=diagnosis.logic_pattern,
        mistake=diagnosis.mistake,
        root_cause=diagnosis.root_cause,
        hint=diagnosis.hint,
        file_path=filepath,
        language=lang,
    )
    console.print("[dim]Logged to mistake tracker.[/dim]")


def run_review(filepath, lang):
    try:
        with open(filepath, "r") as f:
            code = f.read()
    except FileNotFoundError:
        console.print(f"[red]File not found: {filepath}[/red]")
        return

    console.print(f"[bold cyan]Running[/bold cyan] {filepath} as [bold]{lang}[/bold] for context...")
    result = run_code(filepath, lang)
    console.print(f"Exit code: {result.exit_code} | Duration: {result.duration_ms}ms\n")

    console.print("[yellow]Reviewing with local AI model...[/yellow]")
    try:
        review = review_code(code=code, language=lang, stdout=result.stdout, stderr=result.stderr)
    except Exception as e:  # noqa: BLE001 - surface any AI/network failure without crashing
        console.print(f"[red]AI review failed: {e}[/red]")
        console.print("[dim]Is LM Studio server running on localhost:1234?[/dim]")
        return

    if review.status == "correct" or not review.issues:
        console.print(Panel("No issues found — this code looks correct and sound.", title="✅ Review", style="green"))
        return

    body = ""
    for idx, issue in enumerate(review.issues, start=1):
        body += (
            f"[bold]{idx}. {issue.problem}[/bold]\n"
            f"[cyan]Why it matters:[/cyan] {issue.explanation}\n"
            f"[magenta]Think about:[/magenta] {issue.suggestion}\n\n"
        )
    console.print(Panel(body.strip(), title="🔍 Review — issues found", style="yellow"))

    if click.confirm("\nReveal the corrected code?", default=False):
        console.print("[yellow]Generating fix...[/yellow]")
        try:
            fix = reveal_fix(code=code, language=lang, issues=review.issues)
        except Exception as e:  # noqa: BLE001 - surface any AI/network failure without crashing
            console.print(f"[red]Could not generate fix: {e}[/red]")
            return
        console.print(Panel(fix.corrected_code, title="✅ Corrected code", style="green"))
        console.print(Panel(fix.changes_explanation, title="🧠 What changed and why", style="blue"))


@click.group(invoke_without_command=True)
@click.pass_context
def cli(ctx):
    init_db()
    if ctx.invoked_subcommand is None:
        session()

@cli.command()
@click.argument("path")
def watch(path):
    """Watch a single file, or an entire project folder, and auto-diagnose every save."""
    if os.path.isdir(path):
        console.print(f"[bold green]Watching project[/bold green] {path}")
        console.print(
            "[dim]Save any .py or .sql file anywhere in this folder to trigger a check. "
            "Press Ctrl+C to stop.[/dim]\n"
        )

        event_handler = ProjectChangeHandler()
        observer = Observer()
        observer.schedule(event_handler, path, recursive=True)
        observer.start()

        try:
            while True:
                time_module.sleep(1)
        except KeyboardInterrupt:
            observer.stop()
            console.print("\n[bold]Stopped watching.[/bold]")
        observer.join()
        return

    lang = detect_language(path)
    if lang is None:
        lang = click.prompt("Which language is this?", type=click.Choice(list(LANGUAGE_CONFIG.keys())))

    console.print(f"[bold green]Watching[/bold green] {path} ([bold]{lang}[/bold])")
    console.print("[dim]Save the file in VS Code to trigger a check. Press Ctrl+C to stop.[/dim]\n")

    run_saved_file(path, lang)

    event_handler = CodeChangeHandler(path, lang)
    observer = Observer()
    watch_dir = os.path.dirname(os.path.abspath(path)) or "."
    observer.schedule(event_handler, watch_dir, recursive=False)
    observer.start()

    try:
        while True:
            time_module.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        console.print("\n[bold]Stopped watching.[/bold]")
    observer.join()

@cli.command()
def session():
    """Start an interactive coaching session (choose language, run files, switch anytime)."""
    console.print("[bold green]Welcome to Logic Coach[/bold green]")
    lang = select_language()

    while True:
        run_one_file(lang)

        console.print("\n[bold]What next?[/bold]")
        choice = click.prompt(
            "Choose",
            type=click.Choice(["continue", "switch", "exit"]),
            default="continue",
        )

        if choice == "exit":
            console.print("[bold]Session ended. Goodbye![/bold]")
            break
        elif choice == "switch":
            lang = select_language()


@cli.command()
@click.argument("filepath")
def review(filepath):
    """Review a file for bugs and logical mistakes, even if it runs fine."""
    lang = detect_language(filepath)
    if lang is None:
        lang = click.prompt("Which language is this?", type=click.Choice(list(LANGUAGE_CONFIG.keys())))

    run_review(filepath, lang)


@cli.command()
def stats():
    """Show mistake frequency by logic pattern and language."""
    rows = get_stats()
    if not rows:
        console.print("[yellow]No mistakes logged yet.[/yellow]")
        return

    table = Table(title="Mistake Patterns")
    table.add_column("Pattern", style="cyan")
    table.add_column("Count", style="magenta")
    for pattern, count in rows:
        table.add_row(pattern, str(count))
    console.print(table)

    lang_rows = get_stats_by_language()
    lang_table = Table(title="Mistakes by Language")
    lang_table.add_column("Language", style="cyan")
    lang_table.add_column("Count", style="magenta")
    for lang, count in lang_rows:
        lang_table.add_row(lang, str(count))
    console.print(lang_table)


if __name__ == "__main__":
    cli()