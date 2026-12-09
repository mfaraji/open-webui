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
    confirm_new: bool = False,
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
    :param tools: Optional names of the integrations a run needs, e.g. ["web_search", "calendar"]
    :param confirm_new: Set true only when the person confirmed they want a new one although a similar workflow exists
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
        confirm_new=confirm_new,
        chat_id=metadata.get('chat_id'),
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
    :param tools: New list of integrations a run needs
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
    )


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


async def run_workflow_now(workflow_id: str, __request__: Request = None, __user__: dict = None) -> str:
    """
    Run a workflow once right now, besides its schedule. The result arrives in this conversation as a
    card when it is done.

    :param workflow_id: The id from find_workflows
    :return: The stored workflow and run_started
    """
    return await _call(dana_workflows.run_now, __request__.app, (__user__ or {}).get('id'), workflow_id)


WORKFLOW_TOOLS = [
    create_workflow,
    find_workflows,
    update_workflow,
    pause_workflow,
    resume_workflow,
    stop_workflow,
    run_workflow_now,
]
