"""CLI entry point for the Meeting Agent."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .agent.meeting_agent import MeetingAgent
from .models.meeting import MeetingPlatform
from .models.output import MeetingAnalysis
from .providers.base import DEFAULT_MODELS, PROVIDER_NAMES
from .utils.config import get_settings

app = typer.Typer(
    name="meeting-agent",
    help="AI-powered meeting transcript analyzer — supports Claude, OpenAI, Gemini, and OpenRouter.",
    no_args_is_help=True,
)
console = Console()

# ---------------------------------------------------------------------------
# Shared CLI options (reused across commands)
# ---------------------------------------------------------------------------

_PROVIDER_HELP = (
    f"AI provider to use. Choices: {', '.join(PROVIDER_NAMES)}. "
    "Default: claude"
)
_MODEL_HELP = (
    "Model name override. Defaults per provider: "
    + ", ".join(f"{k}={v}" for k, v in DEFAULT_MODELS.items())
)


def _make_agent(provider: str, model: Optional[str]) -> MeetingAgent:
    settings = get_settings()
    return MeetingAgent(settings, provider=provider, model=model)


# ---------------------------------------------------------------------------
# Output rendering
# ---------------------------------------------------------------------------

def _print_analysis(analysis: MeetingAnalysis, provider_info: str = "") -> None:
    title = "[green]Meeting Summary[/green]"
    if provider_info:
        title += f" [dim]({provider_info})[/dim]"
    console.print(Panel.fit(f"[bold]{analysis.notes.summary}[/bold]", title=title, border_style="green"))

    if analysis.notes.key_points:
        console.print("\n[bold cyan]Key Points[/bold cyan]")
        for p in analysis.notes.key_points:
            console.print(f"  • {p}")

    if analysis.notes.decisions:
        console.print("\n[bold yellow]Decisions[/bold yellow]")
        for d in analysis.notes.decisions:
            console.print(f"  [green]+[/green] {d}")

    if analysis.action_items:
        console.print("\n[bold red]Action Items[/bold red]")
        t = Table(show_header=True, header_style="bold")
        t.add_column("Action")
        t.add_column("Owner")
        t.add_column("Priority")
        t.add_column("Deadline")
        for item in sorted(analysis.action_items, key=lambda x: x.priority.value):
            clr = {"high": "red", "medium": "yellow", "low": "green"}[item.priority.value]
            t.add_row(item.action, item.owner, f"[{clr}]{item.priority.value.upper()}[/{clr}]", item.deadline or "—")
        console.print(t)

    if analysis.todos:
        console.print("\n[bold blue]To-Do List[/bold blue]")
        for todo in analysis.todos:
            assignee = f" → {todo.assignee}" if todo.assignee else ""
            due = f" (due {todo.due_date})" if todo.due_date else ""
            console.print(f"  [ ] [{todo.priority.value.upper()}] {todo.task}{assignee}{due}")

    if analysis.notes.open_questions:
        console.print("\n[bold magenta]Open Questions[/bold magenta]")
        for q in analysis.notes.open_questions:
            console.print(f"  ? {q}")

    if analysis.topics_covered:
        console.print(f"\n[dim]Topics: {', '.join(analysis.topics_covered)}[/dim]")
    if analysis.sentiment:
        console.print(f"[dim]Sentiment: {analysis.sentiment}[/dim]")


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

@app.command()
def local(
    transcript: Path = typer.Argument(..., help="Path to VTT or plain-text transcript file"),
    meeting_id: str = typer.Option("local-meeting", help="Meeting identifier"),
    title: str = typer.Option("Meeting", help="Meeting title"),
    platform: MeetingPlatform = typer.Option(MeetingPlatform.TEAMS, help="Meeting platform"),
    provider: str = typer.Option("claude", "--provider", "-p", help=_PROVIDER_HELP),
    model: Optional[str] = typer.Option(None, "--model", "-m", help=_MODEL_HELP),
    output_dir: Optional[Path] = typer.Option(None, help="Directory to save output files"),
    save: bool = typer.Option(True, help="Save analysis to files"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Analyze a local transcript file (VTT or plain text)."""
    agent = _make_agent(provider, model)

    status_msg = f"[bold green]Analyzing with {agent._analyzer.provider_info}...[/bold green]"
    with console.status(status_msg):
        analysis = agent.process_local_transcript(
            transcript_path=transcript,
            meeting_id=meeting_id,
            meeting_title=title,
            platform=platform,
            verbose=verbose,
        )

    _print_analysis(analysis, agent._analyzer.provider_info)
    if save:
        path = agent.save_analysis(analysis, output_dir=output_dir)
        console.print(f"\n[green]✓ Report saved to {path}[/green]")


@app.command()
def teams(
    user_id: str = typer.Argument(..., help="Azure AD user ID or UPN (email)"),
    meeting_id: str = typer.Argument(..., help="Teams online meeting ID"),
    provider: str = typer.Option("claude", "--provider", "-p", help=_PROVIDER_HELP),
    model: Optional[str] = typer.Option(None, "--model", "-m", help=_MODEL_HELP),
    output_dir: Optional[Path] = typer.Option(None),
    save: bool = typer.Option(True),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Fetch and analyze a Microsoft Teams meeting transcript."""
    settings = get_settings()
    if not settings.teams_configured:
        console.print("[red]MS Teams not configured. Set AZURE_* variables in .env[/red]")
        raise typer.Exit(1)

    agent = _make_agent(provider, model)

    async def run() -> MeetingAnalysis:
        return await agent.process_teams_meeting(user_id, meeting_id, verbose=verbose)

    with console.status(f"[bold green]Fetching Teams transcript → {agent._analyzer.provider_info}...[/bold green]"):
        analysis = asyncio.run(run())

    _print_analysis(analysis, agent._analyzer.provider_info)
    if save:
        path = agent.save_analysis(analysis, output_dir=output_dir)
        console.print(f"\n[green]✓ Report saved to {path}[/green]")


@app.command()
def zoom(
    meeting_id: str = typer.Argument(..., help="Zoom meeting ID"),
    provider: str = typer.Option("claude", "--provider", "-p", help=_PROVIDER_HELP),
    model: Optional[str] = typer.Option(None, "--model", "-m", help=_MODEL_HELP),
    output_dir: Optional[Path] = typer.Option(None),
    save: bool = typer.Option(True),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Fetch and analyze a Zoom meeting transcript."""
    settings = get_settings()
    if not settings.zoom_configured:
        console.print("[red]Zoom not configured. Set ZOOM_* variables in .env[/red]")
        raise typer.Exit(1)

    agent = _make_agent(provider, model)

    async def run() -> MeetingAnalysis:
        return await agent.process_zoom_meeting(meeting_id, verbose=verbose)

    with console.status(f"[bold green]Fetching Zoom transcript → {agent._analyzer.provider_info}...[/bold green]"):
        analysis = asyncio.run(run())

    _print_analysis(analysis, agent._analyzer.provider_info)
    if save:
        path = agent.save_analysis(analysis, output_dir=output_dir)
        console.print(f"\n[green]✓ Report saved to {path}[/green]")


@app.command()
def providers() -> None:
    """Show all supported AI providers and their configuration status."""
    settings = get_settings()
    status = settings.configured_providers()

    t = Table(title="AI Providers", show_header=True, header_style="bold")
    t.add_column("Provider", style="bold")
    t.add_column("Status")
    t.add_column("Default Model")
    t.add_column("Example --model values")

    examples = {
        "claude":     "claude-opus-4-8, claude-sonnet-4-6, claude-haiku-4-5",
        "openai":     "gpt-4o, gpt-4o-mini, o1-mini",
        "gemini":     "gemini-2.0-flash, gemini-1.5-pro, gemini-1.5-flash",
        "openrouter": "openai/gpt-4o, google/gemini-pro, meta-llama/llama-3.1-70b-instruct",
        "ollama":     "llama3.2, qwen2.5:7b, qwen2.5:14b, mistral, phi3, gemma2",
    }
    for name, value in status.items():
        if name == "ollama":
            icon = f"[green]local[/green] [dim]({value})[/dim]"
        else:
            icon = "[green]configured[/green]" if value else "[red]missing key[/red]"
        t.add_row(name, icon, DEFAULT_MODELS[name], examples[name])

    console.print(t)
    console.print("\n[dim]Set keys in .env — see .env.example for variable names.[/dim]")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
