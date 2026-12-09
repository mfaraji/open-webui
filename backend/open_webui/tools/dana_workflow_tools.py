"""The personal agent's tools for its workflows: recurring or future work it does for the person.

In the agent's conversations these replace the generic automation tools (see utils/tools.py), so the
agent never writes RRULEs, prompts with placeholders, model ids or tool ids: it describes the work and the
schedule in plain fields, and the server turns them into a workflow (utils/dana_workflows.py).
"""

import logging
from typing import Optional

from fastapi import Request
from open_webui.utils import dana_workflows
from open_webui.utils.json_codec import JSONCodec

log = logging.getLogger(__name__)


def _out(value) -> str:
    return JSONCodec.dumps(value, ensure_ascii=False)


async def _call(fn, *args, **kwargs) -> str:
    try:
        return _out(await fn(*args, **kwargs))
    except LookupError:
        return _out({'error': 'No such workflow. Call find_workflows to get the right id.'})
    except (dana_workflows.WorkflowError, PermissionError) as e:
        return _out({'error': str(e)})
    except ValueError as e:
        return _out({'error': f'Invalid schedule: {e}'})
    except Exception as e:  # pragma: no cover - reported to the model, logged for us
        log.exception('workflow tool failed')
        return _out({'error': str(e)})


async def create_workflow(
    name: str,
    objective: str,
    schedule: dict,
    instructions: str = '',
    tools: Optional[list] = None,
    deliver: str = 'conversation',
    confirm_new: bool = False,
    channel: Optional[str] = None,
    __request__: Request = None,
    __user__: dict = None,
    __metadata__: dict = None,
) -> str:
    """
    Create a workflow: work you will do for the person by yourself later, on a schedule, including when
    the app is closed. Only call this when they clearly asked for recurring work, something done at a
    future time, or something to watch and report on; never while they are only discussing or exploring
    an idea, and never for a question you can answer now. Call find_workflows first: if one already does
    this, change it with update_workflow instead. Infer what you reasonably can (name, objective, time,
    days, their time zone) and ask only for what you cannot. Email and calendar event triggers are not
    available: for "when X happens" offer to check on a schedule (e.g. every hour) and say so.
    After it is created, confirm it to the person from the returned schedule_text and next_runs_local.

    :param name: Short name in the person's language, e.g. "Morning news digest"
    :param objective: What each run should achieve, in one or two sentences
    :param schedule: When to run, in the person's local time. Fields: type ("once", "hourly", "daily", "weekly" or "monthly"), at ("HH:MM", 24-hour), days (weekly; list of "sa","su","mo","tu","we","th","fr"), day_of_month (monthly), interval (every N units, default 1), start_date and end_date (Gregorian "YYYY-MM-DD"; convert Solar Hijri dates), count (number of runs). Examples: {"type":"daily","at":"08:00"}; {"type":"weekly","days":["sa","tu"],"at":"18:30"}; {"type":"once","start_date":"2026-12-20","at":"09:00"}; {"type":"hourly","interval":2}
    :param instructions: Optional details: sources to use, what to include or leave out, format, length
    :param tools: What a run may use; it gets nothing else. Any of "web_search", "calendar", "tasks", "memory", "notes", or an integration as "integration:<id>" (e.g. "integration:telegram-mcp"). Refused if the person's account may not use it; the error lists what is available. A run never changes anything outside Dana by itself: calendar and task changes, and integration calls that change something, wait for the person's approval on a card
    :param deliver: Where each result goes: "conversation" (a card in the workflow's channel, or the main conversation when it has none, plus a phone notification; the default), "conversation_silent" (the card, no notification), "origin" (a card in this conversation plus a notification) or "notification" (a notification only). Use what the person asked for
    :param confirm_new: Set true only when the person confirmed they want a new one although a similar workflow exists
    :param channel: Leave empty to keep it in the conversation you are in (this channel, or the main conversation). Give a channel name only when the person asks for the work to report in another channel, or "main" for the main conversation
    :return: The stored workflow (with schedule_text and next_runs_local), or duplicate_of with the existing one
    """
    metadata = __metadata__ or {}
    return await _call(
        dana_workflows.create,
        __request__,
        (__user__ or {}).get('id'),
        name=name,
        objective=objective,
        instructions=instructions,
        schedule=schedule,
        tools=tools,
        deliver=deliver,
        confirm_new=confirm_new,
        chat_id=metadata.get('chat_id'),
        channel=channel,
    )


async def find_workflows(
    query: str = '',
    status: str = 'all',
    __user__: dict = None,
) -> str:
    """
    Find the person's workflows, to answer questions about them or to get the id before changing one
    ("my morning digest", "the price check"). Lists each with its schedule, next run, last result and errors.

    :param query: Optional words from its name or objective; empty lists them all
    :param status: "active", "paused", "ended" or "all"
    :return: JSON list of workflows
    """

    async def go():
        user_id = (__user__ or {}).get('id')
        user = await dana_workflows._user(user_id)
        rows = await dana_workflows.list_rows(user_id, status if status in ('active', 'paused', 'ended') else 'all', query)
        if not rows and query:
            rows = await dana_workflows.list_rows(user_id, status if status in ('active', 'paused', 'ended') else 'all')
        return await dana_workflows.views(rows, user.timezone)

    return await _call(go)


async def update_workflow(
    workflow_id: str,
    name: Optional[str] = None,
    objective: Optional[str] = None,
    instructions: Optional[str] = None,
    schedule: Optional[dict] = None,
    tools: Optional[list] = None,
    deliver: Optional[str] = None,
    channel: Optional[str] = None,
    __user__: dict = None,
) -> str:
    """
    Change an existing workflow when the person asks ("move my digest to 9", "also include sport").
    Only the fields you pass change; a new schedule replaces the old one entirely (same fields as in
    create_workflow). Confirm the change from the returned schedule_text and next_runs_local.

    :param workflow_id: The id from find_workflows
    :param name: New name
    :param objective: New objective
    :param instructions: New instructions (replaces the old ones)
    :param schedule: New schedule, e.g. {"type":"daily","at":"09:00"}
    :param tools: New list of what a run may use (same names as in create_workflow; replaces the old list)
    :param deliver: New destination for results (same values as in create_workflow)
    :param channel: Move the workflow to this channel (by name), or "main" for the main conversation ("move my workout plan to Fitness"); its results report there from now on
    :return: The stored workflow after the change
    """
    return await _call(
        dana_workflows.update,
        (__user__ or {}).get('id'),
        workflow_id,
        name=name,
        objective=objective,
        instructions=instructions,
        schedule=schedule,
        tools=tools,
        deliver=deliver,
        channel=channel,
    )


async def get_workflow_history(workflow_id: str, limit: int = 5, __user__: dict = None) -> str:
    """
    Look into a workflow's recent runs when the person asks what it did, why it failed or did not arrive,
    or whether it ran ("did my digest run today?", "why didn't I get the price alert?"). Gives each run's
    trigger (schedule or manual), time, outcome and error, the tools it used and which failed, approvals
    still waiting, how the result was delivered (card, notification), runs skipped or cut off by a restart,
    and a short diagnosis. Explain it in plain words; never show ids or raw errors unless asked.

    :param workflow_id: The id from find_workflows
    :param limit: How many recent runs to look at (1-20, default 5)
    :return: JSON with workflow, running_now, runs, skipped_or_interrupted and diagnosis
    """
    return await _call(dana_workflows.history, (__user__ or {}).get('id'), workflow_id, limit)


async def pause_workflow(workflow_id: str, __user__: dict = None) -> str:
    """
    Pause a workflow until the person asks to resume it.

    :param workflow_id: The id from find_workflows
    :return: The stored workflow
    """
    return await _call(dana_workflows.pause, (__user__ or {}).get('id'), workflow_id)


async def resume_workflow(workflow_id: str, __user__: dict = None) -> str:
    """
    Resume a paused or stopped workflow on its schedule.

    :param workflow_id: The id from find_workflows
    :return: The stored workflow with its next runs
    """
    return await _call(dana_workflows.resume, (__user__ or {}).get('id'), workflow_id)


async def stop_workflow(workflow_id: str, __user__: dict = None) -> str:
    """
    Stop a workflow for good when the person no longer wants it ("cancel", "stop doing that"). It is
    kept with its past results and can be resumed later.

    :param workflow_id: The id from find_workflows
    :return: The stored workflow
    """
    return await _call(dana_workflows.stop, (__user__ or {}).get('id'), workflow_id)


async def run_workflow_now(
    workflow_id: str, __request__: Request = None, __user__: dict = None, __metadata__: dict = None
) -> str:
    """
    Run a workflow once right now, besides its schedule. It never runs twice at once: if it is already
    running, nothing new starts (already_running). The result is delivered like a scheduled one.

    :param workflow_id: The id from find_workflows
    :return: The stored workflow with run_started, or already_running
    """
    metadata = __metadata__ or {}
    # One request per reply: the same tool call retried in this reply never starts a second run.
    key = metadata.get('message_id') or metadata.get('assistant_message_id')
    return await _call(
        dana_workflows.run_now,
        __request__.app,
        (__user__ or {}).get('id'),
        workflow_id,
        key=f'tool:{key}' if key else None,
    )


WORKFLOW_TOOLS = [
    create_workflow,
    find_workflows,
    get_workflow_history,
    update_workflow,
    pause_workflow,
    resume_workflow,
    stop_workflow,
    run_workflow_now,
]


def tools_for(dana_category: bool) -> Optional[list]:
    """The automation tools of this call, by who is verifiably acting (utils/dana_context.py), not by which
    tool categories the model turns on: the agent gets its workflow tools; a 'dana'-engine call outside the
    agent's own conversations gets none (it may not manage the agent's workflows, and Chat automations are
    not made on that engine); None means the upstream Chat automation tools."""
    from open_webui.utils import dana_context

    if dana_context.actor() == dana_context.AGENT:
        from open_webui.tools.dana_channel_tools import CHANNEL_TOOLS

        return list(WORKFLOW_TOOLS) + ([] if dana_context.run() else list(CHANNEL_TOOLS))
    if dana_category:
        return []
    return None
