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
from .utils.config import get_settings

app = typer.Typer(
    name="meeting-agent",
    help="Claude-powered meeting transcript analyzer for MS Teams and Zoom.",
    no_args_is_help=True,
)
console = Console()


def _print_analysis(analysis: MeetingAnalysis) -> None:
    """Print a rich-formatted analysis report."""
    console.print(Panel.fit(
        f"[bold]{analysis.notes.summary}[/bold]",
        title="[green]Meeting Summary[/green]",
        border_style="green",
    ))

    if analysis.notes.key_points:
        console.print("\n[bold cyan]Key Points[/bold cyan]")
        for point in analysis.notes.key_points:
            console.print(f"  • {point}")

    if analysis.notes.decisions:
        console.print("\n[bold yellow]Decisions[/bold yellow]")
        for d in analysis.notes.decisions:
            console.print(f"  ✓ {d}")

    if analysis.action_items:
        console.print("\n[bold red]Action Items[/bold red]")
        table = Table(show_header=True, header_style="bold")
        table.add_column("Action")
        table.add_column("Owner")
        table.add_column("Priority")
        table.add_column("Deadline")
        for item in sorted(analysis.action_items, key=lambda x: x.priority.value):
            color = {"high": "red", "medium": "yellow", "low": "green"}[item.priority.value]
            table.add_row(
                item.action,
                item.owner,
                f"[{color}]{item.priority.value.upper()}[/{color}]",
                item.deadline or "—",
            )
        console.print(table)

    if analysis.todos:
        console.print("\n[bold blue]To-Do List[/bold blue]")
        for todo in analysis.todos:
            assignee = f" → {todo.assignee}" if todo.assignee else ""
            due = f" (due {todo.due_date})" if todo.due_date else ""
            console.print(f"  ☐ [{todo.priority.value.upper()}] {todo.task}{assignee}{due}")

    if analysis.notes.open_questions:
        console.print("\n[bold magenta]Open Questions[/bold magenta]")
        for q in analysis.notes.open_questions:
            console.print(f"  ? {q}")

    if analysis.topics_covered:
        console.print(f"\n[dim]Topics: {', '.join(analysis.topics_covered)}[/dim]")
    if analysis.sentiment:
        console.print(f"[dim]Sentiment: {analysis.sentiment}[/dim]")


@app.command()
def local(
    transcript: Path = typer.Argument(..., help="Path to VTT or plain-text transcript file"),
    meeting_id: str = typer.Option("local-meeting", help="Meeting identifier"),
    title: str = typer.Option("Meeting", help="Meeting title"),
    platform: MeetingPlatform = typer.Option(MeetingPlatform.TEAMS, help="Meeting platform"),
    output_dir: Optional[Path] = typer.Option(None, help="Directory to save output files"),
    save: bool = typer.Option(True, help="Save analysis to files"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Analyze a local transcript file."""
    settings = get_settings()
    agent = MeetingAgent(settings)

    with console.status("[bold green]Analyzing transcript with Claude...[/bold green]"):
        analysis = agent.process_local_transcript(
            transcript_path=transcript,
            meeting_id=meeting_id,
            meeting_title=title,
            platform=platform,
            verbose=verbose,
        )

    _print_analysis(analysis)

    if save:
        path = agent.save_analysis(analysis, output_dir=output_dir)
        console.print(f"\n[green]✓ Report saved to {path}[/green]")


@app.command()
def teams(
    user_id: str = typer.Argument(..., help="Azure AD user ID or email"),
    meeting_id: str = typer.Argument(..., help="Teams online meeting ID"),
    output_dir: Optional[Path] = typer.Option(None),
    save: bool = typer.Option(True),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Fetch and analyze a Microsoft Teams meeting transcript."""
    settings = get_settings()
    if not settings.teams_configured:
        console.print("[red]MS Teams not configured. Set AZURE_* variables in .env[/red]")
        raise typer.Exit(1)

    agent = MeetingAgent(settings)

    async def run() -> MeetingAnalysis:
        return await agent.process_teams_meeting(user_id, meeting_id, verbose=verbose)

    with console.status("[bold green]Fetching Teams transcript and analyzing...[/bold green]"):
        analysis = asyncio.run(run())

    _print_analysis(analysis)
    if save:
        path = agent.save_analysis(analysis, output_dir=output_dir)
        console.print(f"\n[green]✓ Report saved to {path}[/green]")


@app.command()
def zoom(
    meeting_id: str = typer.Argument(..., help="Zoom meeting ID"),
    output_dir: Optional[Path] = typer.Option(None),
    save: bool = typer.Option(True),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Fetch and analyze a Zoom meeting transcript."""
    settings = get_settings()
    if not settings.zoom_configured:
        console.print("[red]Zoom not configured. Set ZOOM_* variables in .env[/red]")
        raise typer.Exit(1)

    agent = MeetingAgent(settings)

    async def run() -> MeetingAnalysis:
        return await agent.process_zoom_meeting(meeting_id, verbose=verbose)

    with console.status("[bold green]Fetching Zoom transcript and analyzing...[/bold green]"):
        analysis = asyncio.run(run())

    _print_analysis(analysis)
    if save:
        path = agent.save_analysis(analysis, output_dir=output_dir)
        console.print(f"\n[green]✓ Report saved to {path}[/green]")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
