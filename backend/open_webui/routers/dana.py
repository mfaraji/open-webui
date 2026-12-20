"""Dana: a person's tasks and the proposals waiting for their approval.

Mounted at /api/v1/dana. Every route reads and writes only the signed-in user's own rows; another user's id
gets the same 404 as a missing one.
"""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from open_webui.models.dana import (
    AGENT_LIMITS,
    TASK_STATUSES,
    DanaAgents,
    DanaDelegationModel,
    DanaDelegations,
    DanaProposalModel,
    DanaProposals,
    DanaTaskModel,
    DanaTasks,
)
from open_webui.models.users import UserModel
from open_webui.utils import dana_actions, dana_agent, dana_attention, dana_delegation, dana_memory
from open_webui.utils.auth import get_admin_user, get_verified_user
from pydantic import BaseModel, Field

router = APIRouter()


class TaskForm(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    notes: Optional[str] = Field(default=None, max_length=4000)
    due_at: Optional[int] = None


class TaskUpdateForm(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    notes: Optional[str] = Field(default=None, max_length=4000)
    status: Optional[str] = None
    due_at: Optional[int] = None


class ApplyForm(BaseModel):
    # Item ids to apply; omitted means every item still waiting (or the failed ones, on a retry).
    selected: Optional[list[str]] = Field(default=None, max_length=dana_actions.MAX_ITEMS)


@router.get('/tasks', response_model=list[DanaTaskModel])
async def list_tasks(status: Optional[str] = None, user: UserModel = Depends(get_verified_user)):
    if status and status not in TASK_STATUSES:
        raise HTTPException(400, f'status must be one of {", ".join(TASK_STATUSES)}')
    return await DanaTasks.get_by_user(user.id, status=status)


@router.post('/tasks', response_model=DanaTaskModel)
async def create_task(form: TaskForm, user: UserModel = Depends(get_verified_user)):
    if await DanaTasks.count_by_user(user.id) >= 5000:
        raise HTTPException(400, 'Too many tasks; delete some finished ones first')
    task = await DanaTasks.create(user.id, form.title, notes=form.notes, due_at=form.due_at)
    await dana_actions.emit(user.id, 'dana:tasks:changed')
    return task


@router.patch('/tasks/{id}', response_model=DanaTaskModel)
async def update_task(id: str, form: TaskUpdateForm, user: UserModel = Depends(get_verified_user)):
    try:
        task = await DanaTasks.update_by_id_and_user(id, user.id, form.model_dump(exclude_unset=True))
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not task:
        raise HTTPException(404, 'Task not found')
    await dana_actions.emit(user.id, 'dana:tasks:changed')
    return task


@router.delete('/tasks/{id}')
async def delete_task(id: str, user: UserModel = Depends(get_verified_user)):
    if not await DanaTasks.delete_by_id_and_user(id, user.id):
        raise HTTPException(404, 'Task not found')
    await dana_actions.emit(user.id, 'dana:tasks:changed')
    return {'ok': True}


@router.get('/proposals', response_model=list[DanaProposalModel])
async def list_proposals(status: Optional[str] = None, user: UserModel = Depends(get_verified_user)):
    return await DanaProposals.get_by_user(user.id, status=status)


@router.get('/proposals/{id}', response_model=DanaProposalModel)
async def get_proposal(id: str, user: UserModel = Depends(get_verified_user)):
    proposal = await DanaProposals.get_by_id_and_user(id, user.id)
    if not proposal:
        raise HTTPException(404, 'Proposal not found')
    return proposal


@router.post('/proposals/{id}/apply', response_model=DanaProposalModel)
async def apply_proposal(id: str, form: ApplyForm, user: UserModel = Depends(get_verified_user)):
    try:
        return await dana_actions.apply_proposal(user.id, id, form.selected)
    except LookupError:
        raise HTTPException(404, 'Proposal not found')
    except dana_actions.ProposalError as e:
        raise HTTPException(409, str(e))


class ResolveForm(BaseModel):
    outcome: str


@router.post('/proposals/{id}/items/{item_id}/resolve', response_model=DanaProposalModel)
async def resolve_proposal_item(id: str, item_id: str, form: ResolveForm, user: UserModel = Depends(get_verified_user)):
    """The person settles a change whose outcome was not confirmed, after checking: it went through
    ('done') or it did not ('failed', which can then be sent again)."""
    try:
        return await dana_actions.resolve_item(user.id, id, item_id, form.outcome)
    except LookupError:
        raise HTTPException(404, 'Not found')
    except dana_actions.ProposalError as e:
        raise HTTPException(409, str(e))


class EditItemForm(BaseModel):
    # Text fields to change on a call that has not been sent: {"body": "..."}; the server decides which are allowed.
    arguments: dict[str, str] = Field(..., max_length=10)


@router.post('/proposals/{id}/items/{item_id}/edit', response_model=DanaProposalModel)
async def edit_proposal_item(id: str, item_id: str, form: EditItemForm, user: UserModel = Depends(get_verified_user)):
    try:
        return await dana_actions.edit_item(user.id, id, item_id, form.arguments)
    except LookupError:
        raise HTTPException(404, 'Not found')
    except dana_actions.ProposalError as e:
        raise HTTPException(409, str(e))


@router.post('/proposals/{id}/reject', response_model=DanaProposalModel)
async def reject_proposal(id: str, user: UserModel = Depends(get_verified_user)):
    try:
        return await dana_actions.reject_proposal(user.id, id)
    except LookupError:
        raise HTTPException(404, 'Proposal not found')
    except dana_actions.ProposalError as e:
        raise HTTPException(409, str(e))


# Needs attention: what the person snoozed or dismissed. The items themselves are proposals, workflow runs
# and inbox notices; this only remembers what was done with them.


class AttentionSnoozeForm(BaseModel):
    item_key: str = Field(..., min_length=3, max_length=dana_attention.MAX_KEY)
    preset: str = Field(..., max_length=40)


class AttentionItemForm(BaseModel):
    item_key: str = Field(..., min_length=3, max_length=dana_attention.MAX_KEY)


def _attention_call_error(e: Exception):
    if isinstance(e, LookupError):
        return HTTPException(404, 'Not found')
    return HTTPException(400, str(e))


@router.get('/attention')
async def attention_states(user: UserModel = Depends(get_verified_user)):
    return {'states': await dana_attention.states(user.id), 'restore_days': dana_attention.RESTORE_DAYS}


@router.post('/attention/snooze')
async def snooze_attention(form: AttentionSnoozeForm, user: UserModel = Depends(get_verified_user)):
    try:
        row = await dana_attention.snooze(user.id, form.item_key, form.preset, user.timezone)
    except (LookupError, dana_attention.AttentionError) as e:
        raise _attention_call_error(e)
    await dana_actions.emit(user.id, 'dana:attention:changed')
    return {'item_key': row.item_key, 'state': row.state, 'until': row.until}


@router.post('/attention/dismiss')
async def dismiss_attention(form: AttentionItemForm, user: UserModel = Depends(get_verified_user)):
    try:
        row = await dana_attention.dismiss(user.id, form.item_key)
    except (LookupError, dana_attention.AttentionError) as e:
        raise _attention_call_error(e)
    await dana_actions.emit(user.id, 'dana:attention:changed')
    return {'item_key': row.item_key, 'state': row.state, 'until': None}


@router.post('/attention/restore')
async def restore_attention(form: AttentionItemForm, user: UserModel = Depends(get_verified_user)):
    try:
        await dana_attention.restore(user.id, form.item_key)
    except dana_attention.AttentionError as e:
        raise _attention_call_error(e)
    await dana_actions.emit(user.id, 'dana:attention:changed')
    return {'item_key': form.item_key, 'state': None}


# Send to Dana / Continue with Dana


class DelegationForm(BaseModel):
    source_chat_id: str = Field(..., min_length=1, max_length=200)
    source_message_id: str = Field(..., min_length=1, max_length=200)
    scope: str = Field(..., pattern='^(reply|conversation)$')
    mode: str = Field(default='send', pattern='^(send|continue)$')
    instruction: str = Field(..., min_length=1, max_length=dana_delegation.MAX_INSTRUCTION)
    # One of the person's channels to report the outcome in; none: the work stays in its own linked chat.
    channel_id: Optional[str] = Field(default=None, max_length=200)
    # The summary the person reviewed (see /delegations/summary); none: the plain handoff.
    summary: Optional[dict] = None


class SummaryForm(BaseModel):
    source_chat_id: str = Field(..., min_length=1, max_length=200)
    source_message_id: str = Field(..., min_length=1, max_length=200)
    scope: str = Field(..., max_length=20)


class DelegationView(BaseModel):
    """A delegation without its transcript, which only the linked chat needs."""

    id: str
    source_chat_id: str
    source_message_id: str
    scope: str
    mode: str
    instruction: str
    source_title: str = ''
    message_count: int = 0
    files: list[dict] = []
    dana_chat_id: Optional[str] = None
    channel_id: Optional[str] = None
    status: str
    proposal_id: Optional[str] = None
    summary: Optional[str] = None
    error: Optional[str] = None
    created_at: int
    updated_at: int


def _view(d: DanaDelegationModel) -> DelegationView:
    context = d.context or {}
    return DelegationView(
        **d.model_dump(exclude={'context', 'user_id'}),
        source_title=context.get('source_title') or '',
        message_count=context.get('message_count') or 0,
        files=[{'id': f.get('id'), 'name': f.get('name')} for f in context.get('files') or []],
        channel_id=context.get('channel_id'),
    )


def _delegation_error(e: Exception):
    if isinstance(e, LookupError):
        raise HTTPException(404, 'Not found')
    if isinstance(e, dana_delegation.DelegationError):
        raise HTTPException(400, str(e))
    raise e


@router.post('/delegations', response_model=DelegationView)
async def create_delegation(request: Request, form: DelegationForm, user: UserModel = Depends(get_verified_user)):
    try:
        delegation = await dana_delegation.start(request.app, request, user, **form.model_dump())
    except (LookupError, dana_delegation.DelegationError) as e:
        _delegation_error(e)
    return _view(delegation)


@router.post('/delegations/summary')
async def draft_delegation_summary(request: Request, form: SummaryForm, user: UserModel = Depends(get_verified_user)):
    """A draft summary of the conversation to hand over, for the person to read and edit. Creates nothing."""
    try:
        return await dana_delegation.summarize(request.app, request, user, **form.model_dump())
    except (LookupError, dana_delegation.DelegationError) as e:
        _delegation_error(e)


@router.get('/delegations', response_model=list[DelegationView])
async def list_delegations(chat_id: str, user: UserModel = Depends(get_verified_user)):
    """The cards for a chat; for a linked Dana chat, the one request it came from."""
    # A run cut off by a restart never reports back; showing the chat is when that gets noticed.
    await dana_delegation.sweep_stale()
    delegations = await DanaDelegations.get_by_source_chat(user.id, chat_id)
    if not delegations:
        linked = await DanaDelegations.get_by_dana_chat(user.id, chat_id)
        delegations = [linked] if linked else []
    return [_view(d) for d in delegations]


@router.get('/delegations/{id}', response_model=DelegationView)
async def get_delegation(id: str, user: UserModel = Depends(get_verified_user)):
    delegation = await DanaDelegations.get_by_id_and_user(id, user.id)
    if not delegation:
        raise HTTPException(404, 'Not found')
    return _view(delegation)


@router.post('/delegations/{id}/retry', response_model=DelegationView)
async def retry_delegation(request: Request, id: str, user: UserModel = Depends(get_verified_user)):
    try:
        delegation = await dana_delegation.retry(request.app, request, user, id)
    except (LookupError, dana_delegation.DelegationError) as e:
        _delegation_error(e)
    return _view(delegation)


# The person's own agent


class AgentModelView(BaseModel):
    id: str
    name: str


class AgentView(BaseModel):
    available: bool
    name: Optional[str] = None
    base_model_id: Optional[str] = None
    effective_base_model_id: Optional[str] = None
    default_base_model_id: Optional[str] = None
    personality: Optional[str] = None
    instructions: Optional[str] = None
    primary_chat_id: Optional[str] = None
    models: list[AgentModelView] = []
    limits: dict[str, int] = AGENT_LIMITS


class AgentForm(BaseModel):
    # A key that is sent is set; null or "" clears it (a cleared model means the default).
    name: Optional[str] = Field(default=None, max_length=AGENT_LIMITS['name'])
    base_model_id: Optional[str] = None
    personality: Optional[str] = Field(default=None, max_length=AGENT_LIMITS['personality'])
    instructions: Optional[str] = Field(default=None, max_length=AGENT_LIMITS['instructions'])


async def _agent_available(request: Request, user) -> bool:
    try:
        await dana_delegation._dana_model(request.app, request, user)
        return True
    except dana_delegation.DelegationError:
        return False


async def _agent_view(request: Request, user) -> AgentView:
    if not await _agent_available(request, user):
        return AgentView(available=False)
    agent = await DanaAgents.get_or_create(user.id)
    return AgentView(
        available=True,
        name=agent.name,
        base_model_id=agent.base_model_id,
        effective_base_model_id=await dana_agent.effective_base(request.app, user, agent),
        default_base_model_id=dana_agent._preset_base(request.app),
        personality=agent.personality,
        instructions=agent.instructions,
        primary_chat_id=await dana_agent.get_primary(user),
        models=await dana_agent.allowed_models(request.app, user),
    )


@router.get('/agent', response_model=AgentView)
async def get_agent(request: Request, user: UserModel = Depends(get_verified_user)):
    return await _agent_view(request, user)


@router.put('/agent', response_model=AgentView)
async def update_agent(request: Request, form: AgentForm, user: UserModel = Depends(get_verified_user)):
    if not await _agent_available(request, user):
        raise HTTPException(404, 'Not found')
    changes = form.model_dump(exclude_unset=True)
    model_id = (changes.get('base_model_id') or '').strip() or None
    if 'base_model_id' in changes:
        if model_id == dana_agent._preset_base(request.app):
            model_id = None
        if model_id and model_id not in {m['id'] for m in await dana_agent.allowed_models(request.app, user)}:
            raise HTTPException(400, 'This model is not available for your agent')
        changes['base_model_id'] = model_id
    try:
        await DanaAgents.update(user.id, changes)
    except ValueError as e:
        raise HTTPException(400, str(e))
    await dana_actions.emit(user.id, 'dana:agent:changed')
    return await _agent_view(request, user)


@router.get('/agent/primary')
async def get_primary_chat(user: UserModel = Depends(get_verified_user)):
    chat_id = await dana_agent.get_primary(user)
    if not chat_id:
        raise HTTPException(404, 'Not found')
    return {'chat_id': chat_id}


@router.post('/agent/primary')
async def ensure_primary_chat(request: Request, user: UserModel = Depends(get_verified_user)):
    try:
        chat_id = await dana_agent.ensure_primary(request.app, request, user)
    except dana_delegation.DelegationError as e:
        raise HTTPException(400, str(e))
    return {'chat_id': chat_id}


@router.get('/chats/{chat_id}/experience')
async def chat_experience(chat_id: str, user: UserModel = Depends(get_verified_user)):
    """Which experience a conversation opens in, decided here rather than guessed by the app: 'agent' for
    the person's own agent conversations, 'chat' for everything else (including other people's chats)."""
    from open_webui.utils.dana_context import is_agent_chat

    return {'experience': 'agent' if await is_agent_chat(user.id, chat_id) else 'chat'}


class AgentConfigForm(BaseModel):
    allowed_models: list[str] = Field(default_factory=list, max_length=50)


async def _agent_config(request: Request, user) -> dict:
    from open_webui.models.config import Config
    from open_webui.utils.models import get_all_models

    if not getattr(request.app.state, 'MODELS', None):
        await get_all_models(request, user=user)
    models = request.app.state.MODELS or {}
    allowed = list(await Config.get(dana_agent.ALLOWED_MODELS_KEY, []) or [])
    candidates = [
        {'id': model_id, 'name': model.get('name') or model_id, 'compatible': dana_agent.compatible(request.app, model_id)}
        for model_id, model in models.items()
        if model_id != dana_delegation.DANA_MODEL_ID and not model.get('preset')
    ]
    candidates.sort(key=lambda m: (not m['compatible'], m['name'].lower()))
    return {
        'allowed_models': allowed,
        'default_base_model_id': dana_agent._preset_base(request.app),
        'candidates': candidates,
    }


@router.get('/admin/agent-config')
async def get_agent_config(request: Request, user: UserModel = Depends(get_admin_user)):
    return await _agent_config(request, user)


@router.put('/admin/agent-config')
async def set_agent_config(request: Request, form: AgentConfigForm, user: UserModel = Depends(get_admin_user)):
    from open_webui.models.config import Config

    ids = list(dict.fromkeys(i.strip() for i in form.allowed_models if i and i.strip()))
    bad = [i for i in ids if not dana_agent.compatible(request.app, i)]
    if bad:
        raise HTTPException(400, f'These models cannot run the agent: {", ".join(bad)}')
    await Config.upsert({dana_agent.ALLOWED_MODELS_KEY: ids})
    return await _agent_config(request, user)


# Memory visibility: the person's own memories with who may see them, and the per-chat memory switch.


class MemoryCreateForm(BaseModel):
    content: str = Field(..., min_length=1, max_length=8000)
    type: Literal['user', 'context'] = 'user'
    path: Optional[str] = Field(default=None, max_length=300)
    visibility: Literal['shared', 'agent_only'] = 'shared'


class MemoryVisibilityForm(BaseModel):
    visibility: Literal['shared', 'agent_only']


class ChatMemoryForm(BaseModel):
    off: bool


def _memory_view(memory) -> dict:
    return {
        'id': memory.id,
        'type': memory.type,
        'path': memory.path,
        'content': memory.content,
        'visibility': dana_memory.visibility_of(memory),
        'created_by': (memory.meta or {}).get('created_by'),
        'created_at': memory.created_at,
        'updated_at': memory.updated_at,
    }


@router.get('/memories')
async def list_memories(
    visibility: Literal['all', 'shared', 'agent_only'] = 'all',
    user: UserModel = Depends(get_verified_user),
):
    from open_webui.models.memories import Memories
    from open_webui.routers.memories import check_memories_permission

    await check_memories_permission(user)
    with dana_memory.using(dana_memory.OWNER):
        rows = await Memories.get_memories_by_user_id(user.id) or []
    views = [_memory_view(row) for row in rows]
    if visibility != 'all':
        views = [view for view in views if view['visibility'] == visibility]
    return sorted(views, key=lambda view: -(view['updated_at'] or 0))


@router.post('/memories')
async def create_memory(request: Request, form: MemoryCreateForm, user: UserModel = Depends(get_verified_user)):
    from open_webui.routers.memories import AddMemoryForm, add_memory

    with dana_memory.using(dana_memory.OWNER):
        memory = await add_memory(
            request,
            AddMemoryForm(content=form.content, type=form.type, path=form.path, visibility=form.visibility),
            user,
        )
    await dana_actions.emit(user.id, 'dana:memory:changed')
    return _memory_view(memory)


@router.put('/memories/{id}/visibility')
async def set_memory_visibility(id: str, form: MemoryVisibilityForm, user: UserModel = Depends(get_verified_user)):
    from open_webui.models.memories import Memories
    from open_webui.routers.memories import check_memories_permission

    await check_memories_permission(user)
    with dana_memory.using(dana_memory.OWNER):
        memory = await Memories.update_memory_by_id_and_user_id(id, user.id, None, visibility=form.visibility)
    if memory is None:
        raise HTTPException(404, 'Not found')
    await dana_actions.emit(user.id, 'dana:memory:changed')
    return _memory_view(memory)


@router.get('/chats/{id}/memory')
async def get_chat_memory(id: str, user: UserModel = Depends(get_verified_user)):
    from open_webui.models.chats import Chats

    row = await Chats.get_chat_metadata_by_id(id)
    if not row or row.user_id != user.id:
        raise HTTPException(404, 'Not found')
    return {'chat_id': id, 'off': bool((row.meta or {}).get(dana_memory.MEMORY_OFF_KEY))}


@router.put('/chats/{id}/memory')
async def set_chat_memory(id: str, form: ChatMemoryForm, user: UserModel = Depends(get_verified_user)):
    off = await dana_memory.set_memory_off(id, user.id, form.off)
    if off is None:
        raise HTTPException(404, 'Not found')
    await dana_actions.emit(user.id, 'dana:chat:memory', {'chat_id': id, 'off': off})
    return {'chat_id': id, 'off': off}


# The agent's workflows, for the Ongoing work page. Made and changed by talking to the agent; here the
# person can see them and pause, resume, run or stop them. Another user's id gets the same 404 as a missing one.


async def _workflow_call(fn, *args):
    from open_webui.utils import dana_workflows

    try:
        return await fn(*args)
    except LookupError:
        raise HTTPException(404, 'Not found')
    except dana_workflows.WorkflowError as e:
        raise HTTPException(400, str(e))


@router.get('/workflows')
async def list_workflows(
    request: Request,
    status: Literal['active', 'paused', 'ended', 'all'] = 'all',
    user: UserModel = Depends(get_verified_user),
):
    from open_webui.routers.automations import check_automations_permission
    from open_webui.utils import dana_workflows

    await check_automations_permission(request, user)
    rows = await dana_workflows.list_rows(user.id, status)
    return await dana_workflows.views(rows, user.timezone)


@router.get('/workflows/{id}/runs')
async def list_workflow_runs(id: str, request: Request, limit: int = 10, user: UserModel = Depends(get_verified_user)):
    from open_webui.routers.automations import check_automations_permission
    from open_webui.utils import dana_workflows

    await check_automations_permission(request, user)
    if await dana_workflows.get_workflow(user.id, id) is None:
        raise HTTPException(404, 'Not found')
    return await dana_workflows.run_views(id, limit)


@router.get('/workflows/{id}/history')
async def workflow_history(id: str, request: Request, limit: int = 5, user: UserModel = Depends(get_verified_user)):
    from open_webui.routers.automations import check_automations_permission
    from open_webui.utils import dana_workflows

    await check_automations_permission(request, user)
    return await _workflow_call(dana_workflows.history, user.id, id, limit)


@router.post('/workflows/{id}/{action}')
async def act_on_workflow(
    id: str,
    action: Literal['pause', 'resume', 'run', 'stop'],
    request: Request,
    user: UserModel = Depends(get_verified_user),
):
    from open_webui.routers.automations import check_automations_permission
    from open_webui.utils import dana_workflows

    await check_automations_permission(request, user)
    if action == 'run':
        # A repeated request with the same Idempotency-Key (a double tap, a retry) never starts a second run.
        key = (request.headers.get('idempotency-key') or '').strip()[:100] or None
        return await _workflow_call(dana_workflows.run_now, request.app, user.id, id, key)
    fn = {'pause': dana_workflows.pause, 'resume': dana_workflows.resume, 'stop': dana_workflows.stop}[action]
    return await _workflow_call(fn, user.id, id)


# Channels: optional conversations with the same agent, for ongoing topics. The main conversation is not
# one of them and cannot be renamed, archived or deleted. Another user's id gets the same 404 as a missing one.


class ChannelForm(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)


class DefaultChannelForm(BaseModel):
    # The name to give it when it is first made (the app sends it in the person's language).
    name: Optional[str] = Field(default=None, max_length=200)


class ChannelUpdateForm(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    archived: Optional[bool] = None


async def _channel_call(fn, *args):
    from open_webui.utils import dana_channels

    try:
        return await fn(*args)
    except LookupError:
        raise HTTPException(404, 'Not found')
    except (dana_channels.ChannelError, dana_delegation.DelegationError) as e:
        raise HTTPException(400, str(e))


@router.get('/channels')
async def list_channels(user: UserModel = Depends(get_verified_user)):
    from open_webui.utils import dana_channels

    return await dana_channels.views(user.id)


@router.post('/channels/default')
async def ensure_default_channel(request: Request, form: DefaultChannelForm, user: UserModel = Depends(get_verified_user)):
    """The "Everything" channel, made on first use and the same one every time after."""
    from open_webui.utils import dana_channels

    row = await _channel_call(dana_channels.ensure_default, request.app, request, user, form.name)
    return await dana_channels.channel_view(user.id, row)


@router.post('/channels')
async def create_channel(request: Request, form: ChannelForm, user: UserModel = Depends(get_verified_user)):
    from open_webui.utils import dana_channels

    row = await _channel_call(dana_channels.create, request.app, request, user, form.name)
    return await dana_channels.channel_view(user.id, row)


@router.patch('/channels/{id}')
async def update_channel(id: str, form: ChannelUpdateForm, user: UserModel = Depends(get_verified_user)):
    from open_webui.utils import dana_channels

    row = await dana_channels.get(user.id, id)
    if row is None:
        raise HTTPException(404, 'Not found')
    if form.name is not None:
        row = await _channel_call(dana_channels.rename, user, id, form.name)
    if form.archived is not None:
        row = await _channel_call(dana_channels.set_archived, user, id, form.archived)
    return await dana_channels.channel_view(user.id, row)


@router.delete('/channels/{id}')
async def delete_channel(request: Request, id: str, user: UserModel = Depends(get_verified_user)):
    """Deletes the channel and its conversation; its ongoing work moves to the main conversation."""
    from open_webui.utils import dana_channels

    return await _channel_call(dana_channels.delete, request.app, user, id)
