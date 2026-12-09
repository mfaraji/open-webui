"""Dana: a person's tasks and the proposals waiting for their approval.

Mounted at /api/v1/dana. Every route reads and writes only the signed-in user's own rows; another user's id
gets the same 404 as a missing one.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from open_webui.models.dana import (
    TASK_STATUSES,
    DanaDelegationModel,
    DanaDelegations,
    DanaProposalModel,
    DanaProposals,
    DanaTaskModel,
    DanaTasks,
)
from open_webui.models.users import UserModel
from open_webui.utils import dana_actions, dana_delegation
from open_webui.utils.auth import get_verified_user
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


@router.post('/proposals/{id}/reject', response_model=DanaProposalModel)
async def reject_proposal(id: str, user: UserModel = Depends(get_verified_user)):
    try:
        return await dana_actions.reject_proposal(user.id, id)
    except LookupError:
        raise HTTPException(404, 'Proposal not found')
    except dana_actions.ProposalError as e:
        raise HTTPException(409, str(e))


# Send to Dana / Continue with Dana


class DelegationForm(BaseModel):
    source_chat_id: str = Field(..., min_length=1, max_length=200)
    source_message_id: str = Field(..., min_length=1, max_length=200)
    scope: str = Field(..., pattern='^(reply|conversation)$')
    mode: str = Field(default='send', pattern='^(send|continue)$')
    instruction: str = Field(..., min_length=1, max_length=dana_delegation.MAX_INSTRUCTION)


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
