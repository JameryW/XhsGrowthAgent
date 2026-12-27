"""CLI entry point — Typer-based command line interface."""

from __future__ import annotations

import asyncio
import contextlib
import sys
import uuid
from datetime import UTC, datetime
from typing import Any

import typer
from langchain_core.runnables.config import RunnableConfig
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table


def _ensure_utf8_console_streams() -> None:
    """Make stdout/stderr UTF-8 so Rich can print emoji on Chinese Windows.

    A default Windows console is GBK (cp936); Rich's status/panel output contains
    emoji (🚀, 💤 …), and ``print`` then dies with ``UnicodeEncodeError: 'gbk'
    codec can't encode '\\U0001f680'``.  The CLI never got far enough to run the
    workflow.  ``errors="replace"`` keeps an unmappable glyph from killing a run
    even on a stream that cannot be reconfigured.
    """
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if encoding == "utf8":
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            continue


_ensure_utf8_console_streams()

app = typer.Typer(name="pgos", help="Personal Growth OS — AI 时代的个人增长操作系统")
console = Console()


def _require_existing_thread(thread_id: str, values: Any) -> None:
    """Fail honestly on an unknown thread instead of reporting "completed".

    ``aget_state`` returns an empty snapshot for a thread that was never written,
    and the old CLIs rendered that as 状态=completed / 阶段=unknown with exit 0 —
    a typo or a wrong checkpointer looked like a finished workflow.
    """
    if values:
        return
    console.print(
        Panel(
            f"未找到工作流线程: {thread_id}\n\n"
            "请确认 thread_id 正确，并在写它的同一环境查询"
            "（本地开发模式的检查点只写入本机 .xhs/）。",
            title="❌ 线程不存在",
            style="red",
        )
    )
    raise typer.Exit(1)


def _use_psycopg_compatible_loop_on_windows() -> None:
    """psycopg async refuses to run on the Windows ProactorEventLoop.

    ``uvicorn.run``/``asyncio.run`` use the platform default loop; on Windows that
    is Proactor, and every Postgres connection then fails with "Psycopg cannot use
    the 'ProactorEventLoop' to run in async mode", leaving the app in a retry loop
    and silently falling back to SQLite.  Commands that may open a Postgres pool
    (``serve``, ``sync-stats``) switch to the selector loop first.
    """
    if sys.platform != "win32":
        return
    policy_cls = getattr(asyncio, "WindowsSelectorEventLoopPolicy", None)
    if policy_cls is not None:
        asyncio.set_event_loop_policy(policy_cls())


# Phase display configuration
PHASE_STYLES = {
    "idle": "dim",
    "scouting": "cyan",
    "planning": "blue",
    "creating": "yellow",
    "reviewing": "magenta",
    "publishing": "green",
    "analyzing": "orange3",
    "engaging": "purple",
    "completed": "bold green",
    "error": "bold red",
    "stale": "bold yellow",
}

PHASE_ICONS = {
    "idle": "💤",
    "scouting": "🔍",
    "planning": "📋",
    "creating": "✨",
    "reviewing": "👁",
    "publishing": "📤",
    "analyzing": "📊",
    "engaging": "💬",
    "completed": "✅",
    "error": "❌",
    "stale": "⚠️",
}


def format_phase(phase: str) -> str:
    """Format phase with icon and color."""
    icon = PHASE_ICONS.get(phase, "•")
    style = PHASE_STYLES.get(phase, "white")
    return f"[{style}]{icon} {phase}[/{style}]"


@app.command()
def run(
    account_id: str = typer.Option("default", help="账号 ID"),
    phase: str = typer.Option("scouting", help="起始阶段"),
    niche: str = typer.Option(
        "",
        help="垂类赛道（如 家居/美妆）；为空则尝试从账号库解析，本地无 DB 时必须显式指定",
    ),
    dry_run: bool = typer.Option(False, help="模拟运行（不调用真实 API）"),
    auto_publish: bool = typer.Option(False, help="审核通过后自动发布"),
    dev: bool = typer.Option(True, help="开发模式（内存检查点）"),
    jit_mode: str = typer.Option(
        "",
        "--jit-mode",
        help="按 trend/brief 编译 mode-specific JIT 子图；留空使用完整图",
    ),
    verbose: bool = typer.Option(False, help="显示详细日志"),
) -> None:
    """启动增长引擎工作流"""
    from dotenv import load_dotenv

    # 加载 .env 文件
    load_dotenv(override=True)

    # P0-2: same dual-auto hard reject as POST /start
    from backend.services.compliance_policy import DualAutoPublishError, assert_not_dual_auto

    try:
        assert_not_dual_auto(auto_publish=bool(auto_publish))
    except DualAutoPublishError as exc:
        console.print(Panel(str(exc), title="❌ 合规硬拒绝", style="red"))
        raise typer.Exit(2) from exc

    console.print(Panel("🚀 Personal Growth OS · 个人增长操作系统", style="bold green"))

    async def _run() -> None:
        from backend.graph.builder import dev_graph
        from backend.models.router import start_model_provider_preload
        from backend.state.enums import WorkflowMode
        from backend.state.schema import WorkflowPhase

        # Warm provider imports in a daemon thread: awaiting the import here added
        # ~20s to every CLI start on Windows, while leaving it fully lazy stalls
        # the event loop inside the first model call.
        start_model_provider_preload()

        mode = WorkflowMode(jit_mode) if jit_mode else None
        async with dev_graph(mode) as graph:
            thread_id = f"xhs_{account_id}_{uuid.uuid4().hex[:8]}"

            initial_state: dict[str, Any] = {
                "phase": WorkflowPhase(phase),
                "current_agent": "orchestrator",
                "error": None,
                "retry_count": 0,
                "trend_data": {},
                "content_plan": {},
                "copy_content": {},
                "visual_plan": {},
                "publish_result": {},
                "analytics": {},
                "engagement_actions": [],
                "human_feedback": {},
                # No "performance_log" seed (P1a-S2: telemetry goes to the
                # Event store; seeding the key would mark this thread legacy).
                "account_id": account_id,
                "session_id": thread_id,
                "thread_id": thread_id,
                "dry_run": dry_run,
                "auto_publish": auto_publish,
                "created_at": datetime.now(UTC).isoformat(),
                "updated_at": datetime.now(UTC).isoformat(),
            }

            config: RunnableConfig = {"configurable": {"thread_id": thread_id}}

            console.print(f"[dim]Thread: {thread_id}[/dim]")
            console.print(f"[dim]起始阶段: {format_phase(phase)}[/dim]")

            if dry_run:
                console.print("[yellow]⚠️ DRY RUN — 不调用真实 API[/yellow]")
                return

            # D2': agents refuse to compile an invented default niche.  The API
            # resolves it from the account/history (or the request); the CLI has
            # no app DB in local mode, so accept --niche and otherwise try the
            # same resolver before failing with an actionable message instead of
            # a traceback from inside trend_scout.
            resolved_niche = niche.strip()
            if not resolved_niche:
                try:
                    from backend.services.niche_resolver import resolve_account_niche

                    niche_result = await resolve_account_niche(
                        account_id,
                        manual_niche="",
                        cold_start_default="",
                        persist=False,
                    )
                    resolved_niche = niche_result.niche
                except Exception:  # noqa: BLE001 — no DB is a valid local mode
                    resolved_niche = ""
            if not resolved_niche:
                console.print(
                    Panel(
                        "无法解析垂类赛道（niche）。\n\n"
                        "本地无账号库/历史笔记时，请显式指定，例如：\n"
                        f"  xhs-growth run --account-id {account_id} --niche 家居\n\n"
                        "D2': 工作流起点必须提供垂类，不会使用默认值。",
                        title="❌ 缺少垂类",
                        style="red",
                    )
                )
                raise typer.Exit(2)
            initial_state["niche"] = resolved_niche
            console.print(f"[dim]垂类: {resolved_niche}[/dim]")

            try:
                with Progress(
                    SpinnerColumn(),
                    TextColumn("[progress.description]{task.description}"),
                    BarColumn(),
                    console=console,
                ) as progress:
                    task = progress.add_task("执行工作流...", total=None)

                    async for event in graph.astream_events(initial_state, config, version="v2"):
                        if event["event"] == "on_chain_start":
                            agent = event.get("name", "unknown")
                            progress.update(task, description=f"[cyan]执行: {agent}[/cyan]")
                            if verbose:
                                console.print(f"[dim]→ {agent}[/dim]")
                        elif event["event"] == "on_chain_end":
                            agent = event.get("name", "unknown")
                            progress.update(task, description=f"[green]完成: {agent}[/green]")
                            if verbose:
                                console.print(f"[dim]✓ {agent}[/dim]")

                    progress.update(
                        task,
                        description="[bold green]工作流完成[/bold green]",
                        completed=True,
                    )

                result = await graph.aget_state(config)
                final_phase = result.values.get("phase", "unknown")
                console.print(
                    Panel(
                        f"最终阶段: {format_phase(final_phase)}\n"
                        f"当前 Agent: {result.values.get('current_agent', 'unknown')}\n"
                        f"Thread ID: {thread_id}",
                        title="✅ 工作流结果",
                        style="green",
                    )
                )

            except KeyboardInterrupt:
                console.print("\n[yellow]⚠️ 工作流被中断[/yellow]")
                console.print(f"[dim]使用 'xhs-growth resume {thread_id}' 恢复[/dim]")
            except Exception as e:
                console.print(
                    Panel(
                        f"错误类型: {type(e).__name__}\n"
                        f"详情: {e}\n\n"
                        f"[dim]建议: 检查 API 配置或使用 --dry-run 测试[/dim]",
                        title="❌ 执行失败",
                        style="red",
                    )
                )
                raise typer.Exit(1) from e

    asyncio.run(_run())


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", help="监听地址"),
    port: int = typer.Option(8000, help="监听端口"),
    reload: bool = typer.Option(
        False, "--reload", help="开发模式自动重载（生产保持关闭；Windows 沙箱里重启可能退出）"
    ),
) -> None:
    """启动 API 服务"""
    import uvicorn
    from dotenv import load_dotenv

    # 加载 .env 文件
    load_dotenv(override=True)
    _use_psycopg_compatible_loop_on_windows()

    console.print(Panel(f"🌐 启动 API 服务: {host}:{port}", style="bold blue"))

    if reload:
        uvicorn.run("backend.api.app:app", host=host, port=port, reload=True)
        return
    _serve_uvicorn("backend.api.app:app", host=host, port=port)


def _serve_uvicorn(app_path: str, host: str, port: int) -> None:
    """Run uvicorn production-style, with a psycopg-compatible loop on Windows.

    uvicorn hardcodes ``ProactorEventLoop`` on Windows unless it spawns a reload
    subprocess, and psycopg async cannot run on Proactor ("Psycopg cannot use the
    'ProactorEventLoop'").  A Postgres-backed deployment on Windows therefore needs
    the server driven by an explicit ``SelectorEventLoop``.
    """
    import uvicorn

    if sys.platform != "win32":
        uvicorn.run(app_path, host=host, port=port)
        return
    config = uvicorn.Config(app_path, host=host, port=port)
    server = uvicorn.Server(config)
    loop = asyncio.SelectorEventLoop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(server.serve())
    finally:
        loop.close()


@app.command()
def status(thread_id: str = typer.Argument(..., help="工作流线程 ID")) -> None:
    """查看工作流状态"""

    async def _status() -> None:
        from backend.graph.builder import dev_graph
        from backend.state.machine import derive_status

        async with dev_graph() as graph:
            config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
            snapshot = await graph.aget_state(config)
            _require_existing_thread(thread_id, snapshot.values)

            # Use derive_status for accurate status (handles stale, gates, etc.)
            derived = derive_status(snapshot, has_active_task=False)
            phase = snapshot.values.get("phase", "unknown")
            agent = snapshot.values.get("current_agent", "unknown")

            table = Table(title=f"工作流状态: {thread_id}")
            table.add_column("属性", style="cyan")
            table.add_column("值", style="white")

            table.add_row("状态", format_phase(derived.value))
            table.add_row("阶段", format_phase(phase))
            table.add_row("当前 Agent", agent)
            table.add_row("下一步", ", ".join(snapshot.next) if snapshot.next else "完成")
            table.add_row("错误", snapshot.values.get("error", "无") or "无")

            console.print(table)

            if derived.value == "stale":
                console.print(
                    "\n[yellow]⚠️ 工作流处于 STALE 状态（后台任务已终止但仍有待执行节点）[/yellow]"
                )
                console.print("[dim]使用 xhs-growth resume <thread_id> 恢复执行[/dim]")

            # Show performance log if available (P1a-S2: Event store, with the
            # inline checkpoint list still readable for legacy threads).
            from backend.state.events import load_perf_log

            perf_log = await load_perf_log(thread_id, snapshot.values)
            if perf_log and len(perf_log) > 0:
                console.print("\n[dim]性能日志:[/dim]")
                for entry in perf_log[-3:]:
                    console.print(f"  [dim]• {entry}[/dim]")

    asyncio.run(_status())


@app.command("list")
def list_workflows(
    account_id: str | None = typer.Option(None, help="筛选账号 ID"),
    limit: int = typer.Option(10, help="显示数量"),
) -> None:
    """列出活跃工作流"""
    console.print(Panel("📋 工作流列表", style="bold blue"))

    table = Table()
    table.add_column("Thread ID", style="cyan")
    table.add_column("阶段", style="white")
    table.add_column("Agent", style="white")
    table.add_column("创建时间", style="dim")

    async def _list() -> None:
        # In dev mode with memory checkpointer, we can't list threads
        # This is a placeholder for production mode with Postgres
        console.print("[dim]开发模式下无法列出工作流（使用内存检查点）[/dim]")
        console.print("[dim]生产模式将支持从 Postgres 查询[/dim]")

    asyncio.run(_list())


@app.command()
def resume(
    thread_id: str = typer.Argument(..., help="工作流线程 ID"),
    phase: str | None = typer.Option(None, help="指定恢复阶段"),
) -> None:
    """恢复中断的工作流"""

    async def _resume() -> None:
        from langgraph.types import Command

        from backend.graph.builder import dev_graph
        from backend.state.machine import derive_status

        async with dev_graph() as graph:
            config: RunnableConfig = {"configurable": {"thread_id": thread_id}}

            state = await graph.aget_state(config)
            _require_existing_thread(thread_id, state.values)
            current_phase = state.values.get("phase", "unknown")
            derived = derive_status(state, has_active_task=False)

            console.print(f"[cyan]恢复工作流: {thread_id}[/cyan]")
            console.print(f"[dim]当前阶段: {format_phase(current_phase)}[/dim]")
            console.print(f"[dim]状态: {format_phase(derived.value)}[/dim]")

            if state.next:
                console.print(f"[dim]下一步: {', '.join(state.next)}[/dim]")

                # Determine resume input based on gate type
                next_nodes = state.next
                resume_value: Command[Any] | None = (
                    None  # Default: ainvoke(None) for non-gate nodes
                )

                if "review_gate" in next_nodes:
                    console.print("[yellow]⚠️ 工作流停在 review_gate（人工审核）[/yellow]")
                    console.print("[dim]CLI 无法提交审核决定。请通过 API 或前端界面操作：[/dim]")
                    console.print("[dim]  POST /api/review/submit/{thread_id}[/dim]")
                    return  # Don't auto-resume review gate — it needs human decision

                if "draft_gate" in next_nodes:
                    console.print("[yellow]⚠️ 工作流停在 draft_gate（草稿确认）[/yellow]")
                    console.print("[dim]CLI 无法提交草稿。请通过 API 或前端界面操作：[/dim]")
                    console.print("[dim]  POST /api/workflow/submit-draft/{thread_id}[/dim]")
                    return  # Don't auto-resume draft gate — it needs user input

                if "choice_gate" in next_nodes:
                    console.print("[yellow]⚠️ 工作流停在 choice_gate（版本选择）[/yellow]")
                    console.print("[dim]CLI 无法选择版本。请通过 API 或前端界面操作：[/dim]")
                    return  # Don't auto-resume choice gate

                # For dynamic interrupts (ripple_gate, blogger_gate), the node already ran
                # its logic and called interrupt() with a payload — resume with a default
                if state.interrupts:
                    interrupt_val = state.interrupts[0].value
                    if isinstance(interrupt_val, dict):
                        gate_type = interrupt_val.get("gate")
                        if gate_type == "ripple":
                            console.print("[dim]Ripple gate 中断 — 自动 accept[/dim]")
                            resume_value = Command(resume={"action": "accept"})
                        elif gate_type == "blogger":
                            console.print("[dim]Blogger gate 中断 — 自动 skip[/dim]")
                            resume_value = Command(resume={"skip": True})
                        elif gate_type == "draft":
                            console.print("[yellow]⚠️ Draft gate 中断 — 需要用户输入[/yellow]")
                            console.print("[dim]请通过 API 提交草稿[/dim]")
                            return
                        elif gate_type == "choice":
                            console.print("[yellow]⚠️ Choice gate 中断 — 需要用户选择[/yellow]")
                            return

                try:
                    with Progress(
                        SpinnerColumn(),
                        TextColumn("[progress.description]{task.description}"),
                        console=console,
                    ) as progress:
                        task = progress.add_task("恢复执行...", total=None)
                        await graph.ainvoke(resume_value, config)
                        progress.update(task, description="[green]恢复完成[/green]")

                    final_state = await graph.aget_state(config)
                    final_phase = final_state.values.get("phase", "unknown")
                    console.print(
                        Panel(
                            f"最终阶段: {format_phase(final_phase)}",
                            title="✅ 恢复结果",
                            style="green",
                        )
                    )
                except Exception as e:
                    console.print(Panel(f"恢复失败: {e}", title="❌ 错误", style="red"))
            else:
                console.print("[yellow]工作流已完成，无需恢复[/yellow]")

    asyncio.run(_resume())


@app.command()
def logs(
    thread_id: str = typer.Argument(..., help="工作流线程 ID"),
    follow: bool = typer.Option(False, "--follow", "-f", help="实时跟踪日志"),
) -> None:
    """查看工作流日志"""

    async def _logs() -> None:
        from backend.graph.builder import dev_graph

        async with dev_graph() as graph:
            config: RunnableConfig = {"configurable": {"thread_id": thread_id}}

            state = await graph.aget_state(config)
            _require_existing_thread(thread_id, state.values)

            console.print(Panel(f"📝 工作流日志: {thread_id}", style="bold blue"))

            # Show performance log (P1a-S2: Event store first, legacy checkpoint
            # list as fallback).
            from backend.state.events import load_perf_log

            perf_log = await load_perf_log(thread_id, state.values)
            if perf_log:
                console.print("\n[cyan]性能记录:[/cyan]")
                for entry in perf_log:
                    console.print(f"  [dim]• {entry}[/dim]")

    asyncio.run(_logs())


@app.command("sync-stats")
def sync_stats(
    account_id: str = typer.Option("default", help="账号 ID"),
    dry_run: bool = typer.Option(
        True, help="使用 fixture 跑完整导入链路（不访问 creator.xiaohongshu.com）"
    ),
    cookie: str = typer.Option("", help="创作者中心 Cookie（live 同步）"),
    period: str = typer.Option("30d", help="统计周期"),
) -> None:
    """从创作者中心统计页导入账户/笔记数据，分析并沉淀创作风格。"""
    from dotenv import load_dotenv

    load_dotenv(override=True)
    _use_psycopg_compatible_loop_on_windows()
    console.print(Panel("📊 同步创作者中心统计", style="bold cyan"))

    async def _sync() -> None:
        from backend.db.accounts import (
            ensure_tables as ensure_account_tables,
        )
        from backend.db.accounts import get_account_cdp_endpoint
        from backend.db.creative_memory import ensure_tables as ensure_creative_memory_tables
        from backend.db.creator_stats import ensure_tables as ensure_creator_stats_tables
        from backend.db.pool import close_pool, init_pool, is_pool_ready
        from backend.services.creator_stats.pipeline import sync_account_stats

        # CLI has no FastAPI lifespan. A live import must open/prepare the app
        # DB explicitly so account stats and CreativeMemory deposits survive
        # process exit instead of falling back to process-local dictionaries.
        # A fixture dry-run intentionally retains its offline/memory-only
        # behavior, which keeps it usable in CI and on a developer laptop
        # without PostgreSQL.
        opened_pool_here = False
        try:
            if not dry_run:
                try:
                    if not is_pool_ready():
                        await init_pool()
                        opened_pool_here = True
                    # ``init_pool`` opens the pool lazily; acquiring a schema
                    # connection here verifies reachability before a live pull.
                    await asyncio.wait_for(
                        asyncio.gather(
                            ensure_account_tables(),
                            ensure_creator_stats_tables(),
                            ensure_creative_memory_tables(),
                        ),
                        timeout=5.0,
                    )
                except Exception as e:
                    if opened_pool_here:
                        with contextlib.suppress(Exception):
                            await close_pool()
                        opened_pool_here = False
                    console.print(
                        "[red]同步失败：Postgres 不可用；为避免真实导入仅保留在内存中，"
                        f"本次同步未开始（{type(e).__name__}）。[/red]"
                    )
                    raise typer.Exit(1) from e

            # 非干跑：优先 CDP 连账号常驻 Chrome（已登录，cookie jar 自带）；
            # 无绑定再 fallback cookie。
            cdp_endpoint = ""
            if not dry_run:
                try:
                    cdp_endpoint = (await get_account_cdp_endpoint(account_id)).strip()
                except Exception:
                    cdp_endpoint = ""

            # Pass dry_run as-is: no cdp + empty cookie + live mode returns a
            # clear error (never silently write fixture rows under a real id).
            result = await sync_account_stats(
                account_id,
                cookie=cookie,
                dry_run=dry_run,
                period=period,
                cdp_endpoint=cdp_endpoint,
            )
            if result.error:
                console.print(f"[red]同步失败: {result.error}[/red]")
                # Partial success: import may have succeeded while analysis failed
                if (
                    result.account_synced
                    and result.notes_imported + result.notes_updated + result.notes_deleted > 0
                ):
                    console.print(
                        f"[yellow]已导入 notes_imported={result.notes_imported} "
                        f"notes_updated={result.notes_updated} "
                        f"notes_deleted={result.notes_deleted}（分析阶段失败）[/yellow]"
                    )
                raise typer.Exit(1)

            table = Table(title=f"同步结果 — {result.account_id}")
            table.add_column("指标", style="cyan")
            table.add_column("值", style="white")
            table.add_row("source", result.source)
            table.add_row("notes_imported", str(result.notes_imported))
            table.add_row("notes_updated", str(result.notes_updated))
            table.add_row("notes_deleted", str(result.notes_deleted))
            table.add_row("account_synced", str(result.account_synced))
            if result.analysis:
                table.add_row("note_count", str(result.analysis.note_count))
                table.add_row("avg_engagement_rate", f"{result.analysis.avg_engagement_rate:.2%}")
                table.add_row("styles_deposited", str(result.analysis.styles_deposited))
                table.add_row("findings", str(len(result.analysis.findings)))
            if result.niche_resolution:
                nr = result.niche_resolution
                table.add_row(
                    "niche",
                    f"{nr.get('niche') or '—'} ({nr.get('source') or '?'})",
                )
            for mode, items in (result.suggestions or {}).items():
                table.add_row(f"suggestions[{mode}]", str(len(items)))
            console.print(table)
        finally:
            if opened_pool_here:
                with contextlib.suppress(Exception):
                    await close_pool()

    asyncio.run(_sync())


@app.command()
def version() -> None:
    """显示版本信息"""
    from importlib.metadata import version as get_version

    try:
        v = get_version("personal-growth-os")
    except Exception:
        try:
            v = get_version("xhs-growth-engine")
        except Exception:
            v = "0.1.0 (dev)"

    console.print(
        Panel(
            f"版本: {v}\nPython: 3.11+",
            title="📦 Personal Growth OS",
            style="bold green",
        )
    )


@app.command()
def config() -> None:
    """检查配置状态"""
    import os

    from dotenv import load_dotenv

    # 加载 .env 文件
    load_dotenv(override=True)

    console.print(Panel("🔧 配置检查", style="bold blue"))

    required_vars = [
        ("MAGPIE_API_KEY", "magpie 网关（所有 LLM 调用默认出网）"),
        ("MAGPIE_BASE_URL", "magpie 网关地址（默认 10.0.0.10:3425/v1）"),
        ("ANTHROPIC_API_KEY", "Anthropic Claude API（直连已非默认）"),
        ("OPENAI_API_KEY", "OpenAI GPT API（直连已非默认）"),
        ("DASHSCOPE_API_KEY", "阿里云 Qwen API（直连已非默认）"),
        ("XIAOMIMIMO_API_KEY", "MiMo API（直连已非默认）"),
        ("RIPPLE_BASE_URL", "Ripple CAS 服务"),
    ]

    table = Table()
    table.add_column("变量", style="cyan")
    table.add_column("状态", style="white")
    table.add_column("用途", style="dim")

    for var, purpose in required_vars:
        value = os.environ.get(var, "")
        status = "[green]✅ 已配置[/green]" if value else "[yellow]⚠️ 未配置[/yellow]"
        table.add_row(var, status, purpose)

    console.print(table)

    # Check optional vars
    optional_vars = [
        ("POSTGRES_URI", "生产持久化"),
        ("REDIS_URI", "缓存/队列"),
    ]

    console.print("\n[dim]可选配置:[/dim]")
    for var, purpose in optional_vars:
        value = os.environ.get(var, "")
        status = "✅" if value else "⚪"
        console.print(f"  [dim]{status} {var} ({purpose})[/dim]")

    console.print(
        "[dim]DeepSeek 直连已禁用（#756）：所有 LLM 调用经 magpie 出网，"
        "DEEPSEEK_API_KEY 不再参与路由[/dim]"
    )


@app.command()
def login(
    account_id: str = typer.Argument(
        ..., help="账号 ID（需已绑定 chrome_profile_path + cdp_port）"
    ),
    timeout: int = typer.Option(
        300, help="扫码等待超时（秒），超时后自动关闭浏览器（登录态已写入 profile）"
    ),
) -> None:
    """打开该账号 profile 的 headed Chrome 走小红书 creator 扫码登录。

    用 Playwright ``launch_persistent_context(user_data_dir=<account.chrome_profile_path>,
    headless=False)`` 打开 ``https://creator.xiaohongshu.com/login``，等用户扫码。
    登录态写入该账号的 user_data_dir，持久——之后 launcher 启的常驻 CDP Chrome
    复用同一 profile，发布时无需再扫码。

    账号需已绑定 chrome_profile_path（创建账号时自动分配，或经账号管理 API 设置）。
    无绑定 → 报错提示先配置。
    """
    from dotenv import load_dotenv

    load_dotenv(override=True)
    # login opens the app DB (accounts) before touching Chrome. On Windows the
    # default ProactorEventLoop makes every psycopg connection fail, which used
    # to surface as a 30s PoolTimeout instead of "账号不存在".
    _use_psycopg_compatible_loop_on_windows()

    async def _login() -> None:
        from backend.db.accounts import get_account
        from backend.db.pool import init_pool, is_pool_ready

        # The login command is run on the host (Chrome lives there); the DB may
        # be in a container. init_pool is a no-op if already initialized.
        if not is_pool_ready():
            try:
                await init_pool()
            except Exception as e:
                console.print(Panel(f"无法连接数据库: {e}", title="❌ 错误", style="red"))
                raise typer.Exit(1) from e

        account = await get_account(account_id)
        if account is None:
            console.print(
                Panel(
                    f"账号 {account_id} 不存在。先用 `xhs-growth config` 或 API 创建账号。",
                    title="❌ 错误",
                    style="red",
                )
            )
            raise typer.Exit(1)

        if not account.chrome_profile_path:
            console.print(
                Panel(
                    f"账号 {account_id} 未绑定 chrome_profile_path。\n"
                    "创建账号时会自动分配（需设 XHS_CHROME_PROFILES_DIR）；或经账号管理 API 设置。",
                    title="❌ 错误",
                    style="red",
                )
            )
            raise typer.Exit(1)

        from pathlib import Path

        profile_path = account.chrome_profile_path
        Path(profile_path).mkdir(parents=True, exist_ok=True)

        console.print(
            Panel(
                f"账号: {account.name} ({account.id})\n"
                f"Profile: {profile_path}\n"
                f"CDP port: {account.cdp_port or '(未绑定，仅登录用)'}\n"
                f"扫码超时: {timeout}s",
                title="🌐 小红书扫码登录",
                style="bold cyan",
            )
        )

        try:
            from playwright.async_api import async_playwright
        except ImportError as e:
            console.print(
                Panel(
                    "playwright 未安装。运行: pip install -e '.[browser]'",
                    title="❌ 错误",
                    style="red",
                )
            )
            raise typer.Exit(1) from e

        login_url = "https://creator.xiaohongshu.com/login"
        console.print(f"[cyan]打开登录页: {login_url}[/cyan]")
        console.print("[dim]扫码完成后登录态会写入 profile，可关闭浏览器。Ctrl-C 提前退出。[/dim]")

        async with async_playwright() as pw:
            # launch_persistent_context owns the Chrome lifecycle here — this is
            # a one-shot login browser, NOT the always-on CDP Chrome the launcher
            # manages. Closing the context kills it. Login state persists in
            # profile_path for the launcher's CDP Chrome to reuse.
            context = await pw.chromium.launch_persistent_context(
                user_data_dir=profile_path,
                headless=False,
                args=[
                    "--no-first-run",
                    "--no-default-browser-check",
                ],
            )
            page = context.pages[0] if context.pages else await context.new_page()
            try:
                await page.goto(login_url, wait_until="domcontentloaded")
                # Block until timeout or the user closes the window / Ctrl-C.
                # We don't auto-detect login success — the operator closes the
                # browser when done; the profile is already written by then.
                try:
                    await page.wait_for_event("close", timeout=timeout * 1000)
                except Exception:
                    # Timeout — close the browser ourselves. Login state written
                    # so far is persisted in profile_path regardless.
                    console.print(
                        f"[yellow]扫码超时 ({timeout}s)，关闭浏览器。"
                        "已写入的登录态保留在 profile。[/yellow]"
                    )
            except KeyboardInterrupt:
                console.print("\n[yellow]用户中断，关闭浏览器。登录态已写入 profile。[/yellow]")
            finally:
                await context.close()

        console.print(
            Panel(
                f"登录流程结束。Profile: {profile_path}\n"
                "下一步: scripts/chrome-profiles.sh start 启动常驻 CDP Chrome 复用此登录态。",
                title="✅ 完成",
                style="green",
            )
        )

    asyncio.run(_login())


@app.command("capture")
def capture_command(
    content: str = typer.Argument(..., help="Captured note, reflection, URL, or excerpt"),
    title: str = typer.Option("", "--title", "-t", help="Optional capture title"),
    source: str = typer.Option(
        "note", "--source", "-s", help="note | url | conversation | reflection | code | rss"
    ),
    tags: str = typer.Option("", "--tags", help="Comma-separated tags"),
    source_ref: str = typer.Option("", "--ref", help="Optional source URL or reference"),
    owner: str = typer.Option("local", "--owner", help="Owner user id"),
    distill: bool = typer.Option(False, "--distill", help="Immediately distill to proposal"),
) -> None:
    """Quickly capture an idea or observation into the Personal Growth Capture Inbox."""
    from backend.db.captures import CaptureSourceKind
    from backend.services.capture_service import create_capture, distill_capture

    try:
        source_kind = CaptureSourceKind(source.strip().lower())
    except ValueError as exc:
        raise typer.BadParameter(f"Invalid source kind: {source}") from exc

    parsed_tags = [t.strip() for t in tags.replace("，", ",").split(",") if t.strip()]

    async def _run() -> None:
        item = await create_capture(
            owner_user_id=owner,
            content=content,
            source_kind=source_kind,
            title=title,
            source_ref=source_ref,
            tags=parsed_tags,
        )
        summary_lines = [
            f"ID: {item.capture_id}",
            f"Title: {item.title}",
            (
                f"Source: {item.source_kind.value} "
                f"(trust={item.trust_class}, verified={item.verified})"
            ),
        ]
        if item.tags:
            summary_lines.append(f"Tags: {', '.join(item.tags)}")
        if distill:
            result = await distill_capture(item.capture_id, owner_user_id=owner)
            if result is not None:
                updated, proposal = result
                thesis = (updated.distilled_card or {}).get("thesis", "")
                summary_lines.append(f"Status: {updated.status.value}")
                summary_lines.append(f"Proposal: {proposal.proposal_id} ({thesis})")
        console.print(Panel("\n".join(summary_lines), title="Capture Saved", style="cyan"))

    asyncio.run(_run())


@app.command("scorecard")
def scorecard_command(
    owner: str = typer.Option("local", "--owner", help="Owner user id"),
    period_days: int = typer.Option(7, "--period-days", min=1, max=365),
    json_output: bool = typer.Option(False, "--json", help="Print raw JSON"),
) -> None:
    """Show the 4D Personal Growth Scorecard from durable local records."""
    from backend.services.growth_scorecard import compute_growth_scorecard

    async def _run() -> None:
        card = await compute_growth_scorecard(
            owner_user_id=owner,
            period_days=period_days,
        )
        if json_output:
            console.print_json(data=card.model_dump(mode="json"))
            return
        composite = (
            f"{card.composite_score:.1f}" if card.composite_score is not None else "no data yet"
        )
        table = Table(title=f"Personal Growth Scorecard ({period_days}d)")
        table.add_column("Dimension")
        table.add_column("Weight")
        table.add_column("Value")
        table.add_column("Samples")
        table.add_column("Notes")
        for dim in card.dimensions.values():
            table.add_row(
                dim.key,
                f"{int(dim.weight * 100)}%",
                f"{dim.value:.1f}" if dim.has_data and dim.value is not None else "—",
                str(dim.sample_count),
                dim.empty_reason or "",
            )
        console.print(
            Panel(
                f"Owner: {owner}\nComposite: {composite}\n"
                f"Observed dimensions: {card.observed_dimensions}/4",
                title="Personal Growth Scorecard",
                style="cyan",
            )
        )
        console.print(table)

    asyncio.run(_run())


@app.command("reviews")
def reviews_command(
    owner: str = typer.Option("local", "--owner", help="Owner user id"),
    limit: int = typer.Option(10, "--limit", min=1, max=100),
    json_output: bool = typer.Option(False, "--json", help="Print raw JSON"),
) -> None:
    """List saved periodic Personal Growth review briefs."""
    from backend.db.growth_scorecard import list_periodic_reviews

    async def _run() -> None:
        rows = await list_periodic_reviews(owner, limit=limit)
        if json_output:
            console.print_json(data=rows)
            return
        if not rows:
            console.print("No periodic reviews yet. Run `xhs-growth generate-review`.")
            return
        for row in rows:
            console.print(
                Panel(
                    str(row.get("markdown_brief") or ""),
                    title=(
                        f"{row.get('review_id', '')} · "
                        f"{row.get('period_days', '')}d · {row.get('created_at', '')}"
                    ),
                    style="cyan",
                )
            )

    asyncio.run(_run())


@app.command("generate-review")
def generate_review_command(
    owner: str = typer.Option("local", "--owner", help="Owner user id"),
    period_days: int = typer.Option(7, "--period-days", min=1, max=365),
    json_output: bool = typer.Option(False, "--json", help="Print raw JSON"),
) -> None:
    """Generate and persist a periodic Personal Growth review brief."""
    from backend.services.periodic_review import generate_periodic_review

    async def _run() -> None:
        review = await generate_periodic_review(
            owner_user_id=owner,
            period_days=period_days,
            persist=True,
        )
        if json_output:
            console.print_json(data=review)
            return
        console.print(
            Panel(
                f"Review: {review.get('review_id')}\n"
                f"Snapshot: {review.get('snapshot_id')}\n"
                f"Period: {review.get('period_days')}d",
                title="Periodic Review Generated (read-only)",
                style="cyan",
            )
        )

    asyncio.run(_run())


@app.command("archive-export")
def archive_export_command(
    owner: str = typer.Option("local", "--owner", help="Owner user id"),
    output: str = typer.Option("", "--output", "-o", help="Write archive JSON to path"),
) -> None:
    """Export a checksum-verified Portable Personal Archive."""
    import json
    from pathlib import Path

    from backend.services.personal_archive import (
        export_personal_archive,
        verify_personal_archive,
    )

    async def _run() -> None:
        archive = await export_personal_archive(owner_user_id=owner)
        verification = verify_personal_archive(archive)
        if not verification["valid"]:
            console.print("Archive verification failed", style="red")
            raise typer.Exit(1)
        written = ""
        if output.strip():
            target = Path(output).expanduser()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps(archive, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            written = str(target)
        lines = [
            f"Owner: {owner}",
            f"Person: {archive['manifest']['person_id']}",
            f"Files: {archive['manifest']['file_count']}",
            f"SHA-256: {'valid' if verification['valid'] else 'invalid'}",
        ]
        if written:
            lines.append(f"Written: {written}")
        console.print(Panel("\n".join(lines), title="Portable Archive Exported", style="cyan"))

    asyncio.run(_run())


@app.command("archive-restore")
def archive_restore_command(
    path: str = typer.Argument(..., help="Exported archive JSON file path"),
    owner: str = typer.Option("local", "--owner", help="Owner user id"),
    apply: bool = typer.Option(
        False,
        "--apply",
        help="Write restored data (default is a dry-run preview)",
    ),
    json_output: bool = typer.Option(False, "--json", help="Print raw JSON"),
) -> None:
    """Verify and restore a Portable Personal Archive (dry-run unless --apply)."""
    import json
    from pathlib import Path

    from backend.services.archive_restore import restore_personal_archive

    source = Path(path).expanduser()
    if not source.is_file():
        raise typer.BadParameter(f"Archive file not found: {path}")
    try:
        archive = json.loads(source.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise typer.BadParameter(f"Archive file is not valid JSON: {exc}") from exc

    async def _run() -> None:
        try:
            report = await restore_personal_archive(
                archive,
                owner_user_id=owner,
                dry_run=not apply,
            )
        except ValueError as exc:
            console.print(f"Restore rejected: {exc}", style="red")
            raise typer.Exit(1) from exc
        if json_output:
            console.print_json(data=report)
            return
        lines = [
            f"Owner: {owner}",
            f"Mode: {'apply' if apply else 'dry-run'}",
        ]
        for section in (
            "channels",
            "captures",
            "canonical_assets",
            "distribution_runs",
            "model_revisions",
            "decisions",
            "scorecard_snapshots",
            "periodic_reviews",
        ):
            counts = report.get(section, {})
            lines.append(
                f"{section}: restored={counts.get('restored', 0)} "
                f"skipped={counts.get('skipped_existing', 0)}"
            )
        for warning in report.get("warnings", []):
            lines.append(f"warning: {warning}")
        console.print(Panel("\n".join(lines), title="Portable Archive Restore", style="cyan"))

    asyncio.run(_run())


@app.command("adaptive-harness")
def adaptive_harness_command(
    json_output: bool = typer.Option(False, "--json", help="Print raw JSON"),
) -> None:
    """Show the Adaptive Harness gate and controlled variant availability."""
    from backend.harness.adaptive import resolve_controlled_adaptive_policy

    async def _run() -> None:
        resolved = await resolve_controlled_adaptive_policy()
        payload = {
            "allowed": resolved["allowed"],
            "policy_spec": resolved["policy_spec"],
            "budgets": resolved["budgets"],
            "policy_available": resolved["policy"] is not None,
            "gate": resolved["gate"],
        }
        if json_output:
            console.print_json(data=payload)
            return
        gate = resolved["gate"]
        lines = [
            f"Gate status: {gate.get('status')}",
            f"Allowed: {resolved['allowed']}",
            f"Variant: {resolved['policy_spec']}",
            f"Policy available: {resolved['policy'] is not None}",
            f"Reason: {gate.get('reason')}",
        ]
        console.print(Panel("\n".join(lines), title="Adaptive Harness", style="cyan"))

    asyncio.run(_run())


if __name__ == "__main__":
    app()
