"""Dana: a person's own task list, and the proposals Dana makes before it changes anything.

A proposal holds the tasks and calendar changes Dana suggested in a chat. Nothing is written until the
user approves items on the proposal card; each item then records its own outcome, so a retry only
re-runs the items that did not succeed.
"""

import logging
import time
from typing import Any, Optional
from uuid import uuid4

from open_webui.internal.db import Base, get_async_db_context
from pydantic import BaseModel, ConfigDict
from sqlalchemy import JSON, BigInteger, Column, Index, Text, UniqueConstraint, delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)

TASK_STATUSES = ('open', 'done', 'cancelled')
MAX_TASKS_PER_USER = 5000
APPLY_CLAIM_TTL = 5 * 60 * 1_000_000_000  # ns


class DanaTask(Base):
    __tablename__ = 'dana_task'

    id = Column(Text, primary_key=True)
    user_id = Column(Text, nullable=False, index=True)
    title = Column(Text, nullable=False)
    notes = Column(Text, nullable=True)
    status = Column(Text, nullable=False, default='open')
    due_at = Column(BigInteger, nullable=True)  # ns, like calendar_event.start_at
    source_chat_id = Column(Text, nullable=True)
    proposal_id = Column(Text, nullable=True)
    # Set when a proposal created the task: the unique pair is what keeps a retried approval from duplicating it.
    origin_key = Column(Text, nullable=True)
    completed_at = Column(BigInteger, nullable=True)
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)

    __table_args__ = (UniqueConstraint('user_id', 'origin_key', name='uq_dana_task_origin'),)


class DanaProposal(Base):
    __tablename__ = 'dana_proposal'

    id = Column(Text, primary_key=True)
    user_id = Column(Text, nullable=False, index=True)
    chat_id = Column(Text, nullable=True, index=True)
    message_id = Column(Text, nullable=True)
    title = Column(Text, nullable=False)
    time_zone = Column(Text, nullable=True)
    items = Column(JSON, nullable=False)
    # pending: waiting for the user | applied: every approved item succeeded | partial: some failed | rejected
    status = Column(Text, nullable=False, default='pending')
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)


class DanaDelegation(Base):
    """A piece of a chat handed to Dana: Dana works on it in its own linked chat, and the card in the
    source chat follows it. The context is a snapshot taken when it was sent, so a retry sees the same."""

    __tablename__ = 'dana_delegation'

    id = Column(Text, primary_key=True)
    user_id = Column(Text, nullable=False, index=True)
    source_chat_id = Column(Text, nullable=False, index=True)
    source_message_id = Column(Text, nullable=False)  # the reply the card hangs under
    scope = Column(Text, nullable=False)  # reply | conversation
    mode = Column(Text, nullable=False)  # send | continue
    instruction = Column(Text, nullable=False)
    context = Column(JSON, nullable=False)  # {source_title, transcript, message_count, files}
    dana_chat_id = Column(Text, nullable=True, index=True)
    # queued | running | needs_approval | done | failed
    status = Column(Text, nullable=False, default='queued')
    proposal_id = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)


class DanaAgent(Base):
    """A person's own agent: the name, model and personality they chose. The engine stays the shared 'dana'
    preset; these settings are applied to each request, so renaming or switching models keeps every chat."""

    __tablename__ = 'dana_agent'

    id = Column(Text, primary_key=True)
    user_id = Column(Text, nullable=False, unique=True, index=True)
    name = Column(Text, nullable=True)
    base_model_id = Column(Text, nullable=True)  # null: the preset's own base model
    personality = Column(Text, nullable=True)
    instructions = Column(Text, nullable=True)
    primary_chat_id = Column(Text, nullable=True)
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)


class DanaAgentModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: Optional[str] = None
    base_model_id: Optional[str] = None
    personality: Optional[str] = None
    instructions: Optional[str] = None
    primary_chat_id: Optional[str] = None
    created_at: int
    updated_at: int


class DanaTaskModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    title: str
    notes: Optional[str] = None
    status: str
    due_at: Optional[int] = None
    source_chat_id: Optional[str] = None
    proposal_id: Optional[str] = None
    origin_key: Optional[str] = None
    completed_at: Optional[int] = None
    created_at: int
    updated_at: int


class DanaProposalModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    chat_id: Optional[str] = None
    message_id: Optional[str] = None
    title: str
    time_zone: Optional[str] = None
    items: list[dict[str, Any]]
    status: str
    created_at: int
    updated_at: int


class DanaDelegationModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    source_chat_id: str
    source_message_id: str
    scope: str
    mode: str
    instruction: str
    context: dict[str, Any]
    dana_chat_id: Optional[str] = None
    status: str
    proposal_id: Optional[str] = None
    summary: Optional[str] = None
    error: Optional[str] = None
    created_at: int
    updated_at: int


def _now() -> int:
    return time.time_ns()


class DanaTasksTable:
    async def create(
        self,
        user_id: str,
        title: str,
        *,
        notes: Optional[str] = None,
        due_at: Optional[int] = None,
        source_chat_id: Optional[str] = None,
        proposal_id: Optional[str] = None,
        origin_key: Optional[str] = None,
        db: Optional[AsyncSession] = None,
    ) -> Optional[DanaTaskModel]:
        """Create a task. With origin_key, a second create for the same key returns the first task instead."""
        now = _now()
        row = DanaTask(
            id=str(uuid4()),
            user_id=user_id,
            title=title.strip(),
            notes=(notes or '').strip() or None,
            status='open',
            due_at=due_at,
            source_chat_id=source_chat_id,
            proposal_id=proposal_id,
            origin_key=origin_key,
            created_at=now,
            updated_at=now,
        )
        async with get_async_db_context(db) as db:
            try:
                db.add(row)
                await db.commit()
            except IntegrityError:
                await db.rollback()
                if origin_key:
                    return await self.get_by_origin(user_id, origin_key, db=db)
                raise
            return DanaTaskModel.model_validate(row)

    async def get_by_origin(self, user_id: str, origin_key: str, db: Optional[AsyncSession] = None):
        async with get_async_db_context(db) as db:
            row = await db.scalar(
                select(DanaTask).where(DanaTask.user_id == user_id, DanaTask.origin_key == origin_key)
            )
            return DanaTaskModel.model_validate(row) if row else None

    async def get_by_user(
        self, user_id: str, status: Optional[str] = None, limit: int = 500, db: Optional[AsyncSession] = None
    ) -> list[DanaTaskModel]:
        async with get_async_db_context(db) as db:
            query = select(DanaTask).where(DanaTask.user_id == user_id)
            if status:
                query = query.where(DanaTask.status == status)
            # Due tasks first (soonest first), then the newest undated ones.
            query = query.order_by(DanaTask.due_at.is_(None), DanaTask.due_at, DanaTask.created_at.desc())
            rows = (await db.scalars(query.limit(max(1, min(limit, MAX_TASKS_PER_USER))))).all()
            return [DanaTaskModel.model_validate(row) for row in rows]

    async def get_by_id_and_user(self, id: str, user_id: str, db: Optional[AsyncSession] = None):
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(DanaTask).where(DanaTask.id == id, DanaTask.user_id == user_id))
            return DanaTaskModel.model_validate(row) if row else None

    async def update_by_id_and_user(
        self, id: str, user_id: str, changes: dict, db: Optional[AsyncSession] = None
    ) -> Optional[DanaTaskModel]:
        """Apply title/notes/status/due_at changes; a key present with None clears notes or due_at."""
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(DanaTask).where(DanaTask.id == id, DanaTask.user_id == user_id))
            if not row:
                return None
            if 'title' in changes and changes['title'] is not None:
                title = str(changes['title']).strip()
                if not title:
                    raise ValueError('Title cannot be empty')
                row.title = title
            if 'notes' in changes:
                row.notes = (changes['notes'] or '').strip() or None
            if 'due_at' in changes:
                row.due_at = changes['due_at']
            if 'status' in changes and changes['status'] is not None:
                if changes['status'] not in TASK_STATUSES:
                    raise ValueError(f'Status must be one of {", ".join(TASK_STATUSES)}')
                if changes['status'] != row.status:
                    row.completed_at = _now() if changes['status'] == 'done' else None
                row.status = changes['status']
            row.updated_at = _now()
            await db.commit()
            return DanaTaskModel.model_validate(row)

    async def delete_by_id_and_user(self, id: str, user_id: str, db: Optional[AsyncSession] = None) -> bool:
        async with get_async_db_context(db) as db:
            result = await db.execute(delete(DanaTask).where(DanaTask.id == id, DanaTask.user_id == user_id))
            await db.commit()
            return result.rowcount > 0

    async def count_by_user(self, user_id: str, db: Optional[AsyncSession] = None) -> int:
        from sqlalchemy import func

        async with get_async_db_context(db) as db:
            return await db.scalar(select(func.count()).select_from(DanaTask).where(DanaTask.user_id == user_id))


class DanaProposalsTable:
    async def create(
        self,
        user_id: str,
        title: str,
        items: list[dict],
        *,
        chat_id: Optional[str] = None,
        message_id: Optional[str] = None,
        time_zone: Optional[str] = None,
        id: Optional[str] = None,
        db: Optional[AsyncSession] = None,
    ) -> DanaProposalModel:
        now = _now()
        row = DanaProposal(
            id=id or str(uuid4()),
            user_id=user_id,
            chat_id=chat_id,
            message_id=message_id,
            title=title,
            time_zone=time_zone,
            items=items,
            status='pending',
            created_at=now,
            updated_at=now,
        )
        async with get_async_db_context(db) as db:
            db.add(row)
            await db.commit()
            return DanaProposalModel.model_validate(row)

    async def get_by_id_and_user(self, id: str, user_id: str, db: Optional[AsyncSession] = None):
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(DanaProposal).where(DanaProposal.id == id, DanaProposal.user_id == user_id))
            return DanaProposalModel.model_validate(row) if row else None

    async def get_by_user(
        self, user_id: str, status: Optional[str] = None, limit: int = 50, db: Optional[AsyncSession] = None
    ) -> list[DanaProposalModel]:
        async with get_async_db_context(db) as db:
            query = select(DanaProposal).where(DanaProposal.user_id == user_id)
            if status:
                query = query.where(DanaProposal.status == status)
            rows = (
                await db.scalars(query.order_by(DanaProposal.created_at.desc()).limit(max(1, min(limit, 200))))
            ).all()
            return [DanaProposalModel.model_validate(row) for row in rows]

    async def get_by_chat(self, user_id: str, chat_id: str, db: Optional[AsyncSession] = None):
        async with get_async_db_context(db) as db:
            rows = (
                await db.scalars(
                    select(DanaProposal)
                    .where(DanaProposal.user_id == user_id, DanaProposal.chat_id == chat_id)
                    .order_by(DanaProposal.created_at.desc())
                    .limit(20)
                )
            ).all()
            return [DanaProposalModel.model_validate(row) for row in rows]

    async def claim(self, id: str, user_id: str, from_statuses: tuple, db: Optional[AsyncSession] = None) -> bool:
        """Mark a proposal 'applying' so two devices approving at once cannot both write.

        An 'applying' claim older than APPLY_CLAIM_TTL (a crashed worker) can be taken over.
        """
        from sqlalchemy import and_, or_, update

        now = _now()
        async with get_async_db_context(db) as db:
            result = await db.execute(
                update(DanaProposal)
                .where(
                    DanaProposal.id == id,
                    DanaProposal.user_id == user_id,
                    or_(
                        DanaProposal.status.in_(from_statuses),
                        and_(DanaProposal.status == 'applying', DanaProposal.updated_at < now - APPLY_CLAIM_TTL),
                    ),
                )
                .values(status='applying', updated_at=now)
            )
            await db.commit()
            return result.rowcount == 1

    async def save(
        self, id: str, user_id: str, *, items: list[dict], status: str, db: Optional[AsyncSession] = None
    ) -> Optional[DanaProposalModel]:
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(DanaProposal).where(DanaProposal.id == id, DanaProposal.user_id == user_id))
            if not row:
                return None
            row.items = items
            row.status = status
            row.updated_at = _now()
            await db.commit()
            return DanaProposalModel.model_validate(row)


DELEGATION_STATUSES = ('queued', 'running', 'needs_approval', 'done', 'failed')
DELEGATION_FIELDS = ('dana_chat_id', 'status', 'proposal_id', 'summary', 'error')


class DanaDelegationsTable:
    async def create(
        self,
        user_id: str,
        *,
        source_chat_id: str,
        source_message_id: str,
        scope: str,
        mode: str,
        instruction: str,
        context: dict,
        id: Optional[str] = None,
        db: Optional[AsyncSession] = None,
    ) -> DanaDelegationModel:
        now = _now()
        row = DanaDelegation(
            id=id or str(uuid4()),
            user_id=user_id,
            source_chat_id=source_chat_id,
            source_message_id=source_message_id,
            scope=scope,
            mode=mode,
            instruction=instruction,
            context=context,
            status='queued',
            created_at=now,
            updated_at=now,
        )
        async with get_async_db_context(db) as db:
            db.add(row)
            await db.commit()
            return DanaDelegationModel.model_validate(row)

    async def get_by_id(self, id: str, db: Optional[AsyncSession] = None):
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(DanaDelegation).where(DanaDelegation.id == id))
            return DanaDelegationModel.model_validate(row) if row else None

    async def get_by_id_and_user(self, id: str, user_id: str, db: Optional[AsyncSession] = None):
        async with get_async_db_context(db) as db:
            row = await db.scalar(
                select(DanaDelegation).where(DanaDelegation.id == id, DanaDelegation.user_id == user_id)
            )
            return DanaDelegationModel.model_validate(row) if row else None

    async def get_by_source_chat(
        self, user_id: str, chat_id: str, db: Optional[AsyncSession] = None
    ) -> list[DanaDelegationModel]:
        async with get_async_db_context(db) as db:
            rows = (
                await db.scalars(
                    select(DanaDelegation)
                    .where(DanaDelegation.user_id == user_id, DanaDelegation.source_chat_id == chat_id)
                    .order_by(DanaDelegation.created_at)
                    .limit(200)
                )
            ).all()
            return [DanaDelegationModel.model_validate(row) for row in rows]

    async def get_by_dana_chat(self, user_id: str, chat_id: str, db: Optional[AsyncSession] = None):
        async with get_async_db_context(db) as db:
            row = await db.scalar(
                select(DanaDelegation)
                .where(DanaDelegation.user_id == user_id, DanaDelegation.dana_chat_id == chat_id)
                .order_by(DanaDelegation.created_at.desc())
                .limit(1)
            )
            return DanaDelegationModel.model_validate(row) if row else None

    async def update(self, id: str, changes: dict, db: Optional[AsyncSession] = None):
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(DanaDelegation).where(DanaDelegation.id == id))
            if not row:
                return None
            for key, value in changes.items():
                if key not in DELEGATION_FIELDS:
                    raise ValueError(f'Cannot change {key}')
                if key == 'status' and value not in DELEGATION_STATUSES:
                    raise ValueError(f'Unknown status {value}')
                setattr(row, key, value)
            row.updated_at = _now()
            await db.commit()
            return DanaDelegationModel.model_validate(row)

    async def fail_stale(self, older_than_ns: int, db: Optional[AsyncSession] = None) -> int:
        """Mark runs that never finished (e.g. the server restarted mid-run) as failed."""
        from sqlalchemy import update

        now = _now()
        async with get_async_db_context(db) as db:
            result = await db.execute(
                update(DanaDelegation)
                .where(
                    DanaDelegation.status.in_(('queued', 'running')),
                    DanaDelegation.updated_at < now - older_than_ns,
                )
                .values(status='failed', error='interrupted', updated_at=now)
            )
            await db.commit()
            return result.rowcount


AGENT_FIELDS = ('name', 'base_model_id', 'personality', 'instructions')
AGENT_LIMITS = {'name': 40, 'personality': 2000, 'instructions': 4000}


class DanaAgentsTable:
    async def get(self, user_id: str, db: Optional[AsyncSession] = None) -> Optional[DanaAgentModel]:
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(DanaAgent).where(DanaAgent.user_id == user_id))
            return DanaAgentModel.model_validate(row) if row else None

    async def get_or_create(self, user_id: str, db: Optional[AsyncSession] = None) -> DanaAgentModel:
        existing = await self.get(user_id, db=db)
        if existing:
            return existing
        now = _now()
        try:
            async with get_async_db_context(db) as db:
                row = DanaAgent(id=str(uuid4()), user_id=user_id, created_at=now, updated_at=now)
                db.add(row)
                await db.commit()
                return DanaAgentModel.model_validate(row)
        except IntegrityError:
            # Another request created it first.
            return await self.get(user_id)

    async def update(self, user_id: str, changes: dict, db: Optional[AsyncSession] = None) -> DanaAgentModel:
        await self.get_or_create(user_id, db=db)
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(DanaAgent).where(DanaAgent.user_id == user_id))
            for key, value in changes.items():
                if key not in AGENT_FIELDS:
                    raise ValueError(f'Cannot change {key}')
                if isinstance(value, str):
                    value = value.strip() or None
                if value is not None and key in AGENT_LIMITS and len(value) > AGENT_LIMITS[key]:
                    raise ValueError(f'{key} is longer than {AGENT_LIMITS[key]} characters')
                setattr(row, key, value)
            row.updated_at = _now()
            await db.commit()
            return DanaAgentModel.model_validate(row)

    async def set_primary(
        self, user_id: str, chat_id: Optional[str], expected: Optional[str], db: Optional[AsyncSession] = None
    ) -> Optional[str]:
        """Point the agent at a new primary chat only if nobody else changed it meanwhile; returns the winner."""
        from sqlalchemy import update

        await self.get_or_create(user_id, db=db)
        current = DanaAgent.primary_chat_id
        async with get_async_db_context(db) as db:
            await db.execute(
                update(DanaAgent)
                .where(DanaAgent.user_id == user_id, current.is_(None) if expected is None else current == expected)
                .values(primary_chat_id=chat_id, updated_at=_now())
            )
            await db.commit()
            return await db.scalar(select(DanaAgent.primary_chat_id).where(DanaAgent.user_id == user_id))


def dana_chat_ids_select(user_id: str | None):
    """The personal agent's conversations as a subquery: the main one, its channels, the ones made by Send
    or Continue with the agent and the ones its workflows ran in. These belong to the agent experience and
    never to Chat. `user_id=None` covers every account (for queries that reach other people's chats)."""
    from open_webui.models.automations import Automation, AutomationRun
    from open_webui.utils.dana_scope import AGENT, SCOPE_KEY
    from sqlalchemy import true, union

    mine = lambda column: column == user_id if user_id is not None else true()
    return union(
        select(DanaAgent.primary_chat_id).where(mine(DanaAgent.user_id), DanaAgent.primary_chat_id.is_not(None)),
        select(DanaDelegation.dana_chat_id).where(mine(DanaDelegation.user_id), DanaDelegation.dana_chat_id.is_not(None)),
        select(DanaChannel.chat_id).where(mine(DanaChannel.user_id)),
        # Chats that the agent's workflows ran in.
        select(AutomationRun.chat_id)
        .join(Automation, Automation.id == AutomationRun.automation_id)
        .where(
            mine(Automation.user_id),
            AutomationRun.chat_id.is_not(None),
            Automation.meta[SCOPE_KEY].as_string() == AGENT,
        ),
    )


def chat_only(user_id: str | None):
    """Filter for Chat's lists and search: a chat that is not one of the agent's conversations."""
    from open_webui.models.chats import Chat

    return Chat.id.not_in(dana_chat_ids_select(user_id))


DanaAgents = DanaAgentsTable()
DanaTasks = DanaTasksTable()
DanaProposals = DanaProposalsTable()
DanaDelegations = DanaDelegationsTable()


class DanaWorkflowDelivery(Base):
    """How one run of an agent workflow reached the person, kept apart from whether the run itself worked:
    the result card in the agent's conversation, and the phone notification.

    The row is written as `pending` in the same step that records the run, so a restart between the run and
    its delivery leaves a row to finish. Whoever delivers first takes a short lease on the row; the card has a
    message id derived from the run, and the notification is claimed once per run, so finishing a delivery
    twice never shows the person two cards or two notifications."""

    __tablename__ = 'dana_workflow_delivery'

    id = Column(Text, primary_key=True)
    run_id = Column(Text, nullable=False, unique=True, index=True)
    automation_id = Column(Text, nullable=False, index=True)
    user_id = Column(Text, nullable=False, index=True)
    card_chat_id = Column(Text, nullable=True)
    card_message_id = Column(Text, nullable=True)
    card_status = Column(Text, nullable=True)  # pending | posted | failed | skipped
    push_status = Column(Text, nullable=True)  # pending | sent | failed | no_device | skipped
    summary = Column(Text, nullable=True)  # the start of the run's answer, or its error
    error = Column(Text, nullable=True)
    destination = Column(Text, nullable=True)  # conversation | conversation_silent | origin | notification
    attempts = Column(BigInteger, nullable=False, default=0)
    lease_until = Column(BigInteger, nullable=True)  # seconds
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)


class DanaWorkflowDeliveryModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    automation_id: str
    user_id: str
    card_chat_id: Optional[str] = None
    card_message_id: Optional[str] = None
    card_status: Optional[str] = None
    push_status: Optional[str] = None
    summary: Optional[str] = None
    error: Optional[str] = None
    destination: Optional[str] = None
    attempts: int = 0
    lease_until: Optional[int] = None
    created_at: int
    updated_at: int


DELIVERY_OPEN = ('pending',)


class DanaWorkflowDeliveriesTable:
    async def open(
        self, run_id: str, automation_id: str, user_id: str, destination: str
    ) -> DanaWorkflowDeliveryModel:
        """The delivery of a run, written as pending the first time; the existing row after that."""
        now = int(time.time())
        async with get_async_db_context() as db:
            row = DanaWorkflowDelivery(
                id=str(uuid4()),
                run_id=run_id,
                automation_id=automation_id,
                user_id=user_id,
                card_status='pending',
                push_status='pending',
                destination=destination,
                attempts=0,
                created_at=now,
                updated_at=now,
            )
            db.add(row)
            try:
                await db.commit()
                return DanaWorkflowDeliveryModel.model_validate(row)
            except IntegrityError:
                await db.rollback()
            existing = (
                await db.execute(select(DanaWorkflowDelivery).where(DanaWorkflowDelivery.run_id == run_id))
            ).scalar_one()
            return DanaWorkflowDeliveryModel.model_validate(existing)

    async def lease(self, id: str, seconds: int) -> Optional[DanaWorkflowDeliveryModel]:
        """Take the delivery for `seconds` if it is still open and nobody else holds it; None otherwise."""
        from sqlalchemy import or_, update

        now = int(time.time())
        async with get_async_db_context() as db:
            result = await db.execute(
                update(DanaWorkflowDelivery)
                .where(
                    DanaWorkflowDelivery.id == id,
                    or_(
                        DanaWorkflowDelivery.card_status.in_(DELIVERY_OPEN),
                        DanaWorkflowDelivery.push_status.in_(DELIVERY_OPEN),
                    ),
                    or_(DanaWorkflowDelivery.lease_until.is_(None), DanaWorkflowDelivery.lease_until < now),
                )
                .values(
                    lease_until=now + seconds,
                    attempts=DanaWorkflowDelivery.attempts + 1,
                    updated_at=now,
                )
            )
            await db.commit()
            if result.rowcount != 1:
                return None
            row = await db.get(DanaWorkflowDelivery, id)
            await db.refresh(row)
            return DanaWorkflowDeliveryModel.model_validate(row)

    async def update(self, id: str, **fields) -> Optional[DanaWorkflowDeliveryModel]:
        async with get_async_db_context() as db:
            row = await db.get(DanaWorkflowDelivery, id)
            if not row:
                return None
            for key, value in fields.items():
                setattr(row, key, value)
            row.updated_at = int(time.time())
            await db.commit()
            return DanaWorkflowDeliveryModel.model_validate(row)

    async def get_by_run_ids(self, run_ids: list[str]) -> dict[str, DanaWorkflowDeliveryModel]:
        if not run_ids:
            return {}
        async with get_async_db_context() as db:
            rows = (
                await db.execute(select(DanaWorkflowDelivery).where(DanaWorkflowDelivery.run_id.in_(run_ids)))
            ).scalars()
            return {row.run_id: DanaWorkflowDeliveryModel.model_validate(row) for row in rows}

    async def get_open(self, limit: int = 20) -> list[DanaWorkflowDeliveryModel]:
        """Deliveries left unfinished (a restart, or a failed attempt) that nobody holds now."""
        from sqlalchemy import or_

        now = int(time.time())
        async with get_async_db_context() as db:
            rows = (
                await db.execute(
                    select(DanaWorkflowDelivery)
                    .where(
                        or_(
                            DanaWorkflowDelivery.card_status.in_(DELIVERY_OPEN),
                            DanaWorkflowDelivery.push_status.in_(DELIVERY_OPEN),
                        ),
                        or_(DanaWorkflowDelivery.lease_until.is_(None), DanaWorkflowDelivery.lease_until < now),
                    )
                    .order_by(DanaWorkflowDelivery.created_at)
                    .limit(limit)
                )
            ).scalars()
            return [DanaWorkflowDeliveryModel.model_validate(row) for row in rows]


DanaWorkflowDeliveries = DanaWorkflowDeliveriesTable()


class DanaWorkflowExecution(Base):
    """One claimed run of an agent workflow. At most one is `running` per workflow at a time (a partial unique
    index), so a manual run, a second tap, a retried tool call and the scheduler can never run it twice at
    once. `key` makes a request idempotent: the same key always names the same execution. A running
    execution beats a heartbeat; one whose heartbeat stopped (a restart or crash) is closed as interrupted."""

    __tablename__ = 'dana_workflow_execution'

    id = Column(Text, primary_key=True)
    automation_id = Column(Text, nullable=False, index=True)
    user_id = Column(Text, nullable=False, index=True)
    trigger = Column(Text, nullable=False)  # schedule | manual
    key = Column(Text, nullable=False, unique=True)
    status = Column(Text, nullable=False)  # running | done | error | interrupted | skipped
    chat_id = Column(Text, nullable=True)
    run_id = Column(Text, nullable=True)
    detail = Column(Text, nullable=True)
    started_at = Column(BigInteger, nullable=False)  # seconds
    heartbeat_at = Column(BigInteger, nullable=False)
    finished_at = Column(BigInteger, nullable=True)

    __table_args__ = (
        Index(
            'uq_dana_workflow_execution_running',
            'automation_id',
            unique=True,
            postgresql_where=text("status = 'running'"),
            sqlite_where=text("status = 'running'"),
        ),
    )


class DanaWorkflowExecutionModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    automation_id: str
    user_id: str
    trigger: str
    key: str
    status: str
    chat_id: Optional[str] = None
    run_id: Optional[str] = None
    detail: Optional[str] = None
    started_at: int
    heartbeat_at: int
    finished_at: Optional[int] = None


class DanaWorkflowExecutionsTable:
    async def get_by_key(self, key: str) -> Optional[DanaWorkflowExecutionModel]:
        async with get_async_db_context() as db:
            row = (await db.execute(select(DanaWorkflowExecution).where(DanaWorkflowExecution.key == key))).scalar()
            return DanaWorkflowExecutionModel.model_validate(row) if row else None

    async def get_running(self, automation_id: str) -> Optional[DanaWorkflowExecutionModel]:
        async with get_async_db_context() as db:
            row = (
                await db.execute(
                    select(DanaWorkflowExecution).where(
                        DanaWorkflowExecution.automation_id == automation_id, DanaWorkflowExecution.status == 'running'
                    )
                )
            ).scalar()
            return DanaWorkflowExecutionModel.model_validate(row) if row else None

    async def get_by_id(self, id: str) -> Optional[DanaWorkflowExecutionModel]:
        async with get_async_db_context() as db:
            row = await db.get(DanaWorkflowExecution, id)
            return DanaWorkflowExecutionModel.model_validate(row) if row else None

    async def claim(
        self, automation_id: str, user_id: str, trigger: str, key: str
    ) -> tuple[Optional[DanaWorkflowExecutionModel], Optional[DanaWorkflowExecutionModel]]:
        """Atomically start an execution. Returns (claimed, None), or (None, existing) where existing is the
        execution this key already names, or else the one running now."""
        now = int(time.time())
        async with get_async_db_context() as db:
            row = DanaWorkflowExecution(
                id=str(uuid4()),
                automation_id=automation_id,
                user_id=user_id,
                trigger=trigger,
                key=key,
                status='running',
                started_at=now,
                heartbeat_at=now,
            )
            db.add(row)
            try:
                await db.commit()
                return DanaWorkflowExecutionModel.model_validate(row), None
            except IntegrityError:
                await db.rollback()
        return None, (await self.get_by_key(key)) or (await self.get_running(automation_id))

    async def record_skip(self, automation_id: str, user_id: str, trigger: str, key: str, detail: str) -> None:
        """Keep a note that a scheduled run was skipped because another run of the workflow was still going."""
        now = int(time.time())
        async with get_async_db_context() as db:
            db.add(
                DanaWorkflowExecution(
                    id=str(uuid4()),
                    automation_id=automation_id,
                    user_id=user_id,
                    trigger=trigger,
                    key=key,
                    status='skipped',
                    detail=detail[:500],
                    started_at=now,
                    heartbeat_at=now,
                    finished_at=now,
                )
            )
            try:
                await db.commit()
            except IntegrityError:
                await db.rollback()

    async def update(self, id: str, **fields) -> Optional[DanaWorkflowExecutionModel]:
        async with get_async_db_context() as db:
            row = await db.get(DanaWorkflowExecution, id)
            if not row:
                return None
            for key, value in fields.items():
                setattr(row, key, value)
            await db.commit()
            return DanaWorkflowExecutionModel.model_validate(row)

    async def beat(self, id: str) -> bool:
        from sqlalchemy import update

        async with get_async_db_context() as db:
            result = await db.execute(
                update(DanaWorkflowExecution)
                .where(DanaWorkflowExecution.id == id, DanaWorkflowExecution.status == 'running')
                .values(heartbeat_at=int(time.time()))
            )
            await db.commit()
            return result.rowcount == 1

    async def finish(self, id: str, status: str, **fields) -> bool:
        """Close a running execution once; False when it was already closed (e.g. as interrupted)."""
        from sqlalchemy import update

        async with get_async_db_context() as db:
            result = await db.execute(
                update(DanaWorkflowExecution)
                .where(DanaWorkflowExecution.id == id, DanaWorkflowExecution.status == 'running')
                .values(status=status, finished_at=int(time.time()), **fields)
            )
            await db.commit()
            return result.rowcount == 1

    async def get_stale(self, older_than: int) -> list[DanaWorkflowExecutionModel]:
        async with get_async_db_context() as db:
            rows = (
                await db.execute(
                    select(DanaWorkflowExecution).where(
                        DanaWorkflowExecution.status == 'running', DanaWorkflowExecution.heartbeat_at < older_than
                    )
                )
            ).scalars()
            return [DanaWorkflowExecutionModel.model_validate(row) for row in rows]

    async def get_by_run_ids(self, run_ids: list[str]) -> dict[str, DanaWorkflowExecutionModel]:
        if not run_ids:
            return {}
        async with get_async_db_context() as db:
            rows = (
                await db.execute(select(DanaWorkflowExecution).where(DanaWorkflowExecution.run_id.in_(run_ids)))
            ).scalars()
            return {row.run_id: DanaWorkflowExecutionModel.model_validate(row) for row in rows}

    async def list_for(self, automation_id: str, limit: int = 20) -> list[DanaWorkflowExecutionModel]:
        async with get_async_db_context() as db:
            rows = (
                await db.execute(
                    select(DanaWorkflowExecution)
                    .where(DanaWorkflowExecution.automation_id == automation_id)
                    .order_by(DanaWorkflowExecution.started_at.desc())
                    .limit(max(1, min(limit, 100)))
                )
            ).scalars()
            return [DanaWorkflowExecutionModel.model_validate(row) for row in rows]


DanaWorkflowExecutions = DanaWorkflowExecutionsTable()


class DanaChannel(Base):
    """A channel of a person's agent: one more conversation with the same agent, kept for an ongoing topic.

    The conversation is an ordinary chat row (its history, files and messages live there, like the main
    conversation's); this row only names it, ties it to its owner and records whether it is archived. The
    agent, its memory, model and connected accounts are the same in every channel."""

    __tablename__ = 'dana_channel'

    id = Column(Text, primary_key=True)
    user_id = Column(Text, nullable=False, index=True)
    chat_id = Column(Text, nullable=False, unique=True)
    name = Column(Text, nullable=False)
    archived_at = Column(BigInteger, nullable=True)
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)


class DanaChannelModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    chat_id: str
    name: str
    archived_at: Optional[int] = None
    created_at: int
    updated_at: int


class DanaChannelsTable:
    async def create(self, user_id: str, chat_id: str, name: str, db: Optional[AsyncSession] = None) -> DanaChannelModel:
        now = _now()
        async with get_async_db_context(db) as db:
            row = DanaChannel(id=str(uuid4()), user_id=user_id, chat_id=chat_id, name=name, created_at=now, updated_at=now)
            db.add(row)
            await db.commit()
            return DanaChannelModel.model_validate(row)

    async def list(self, user_id: str, db: Optional[AsyncSession] = None) -> list[DanaChannelModel]:
        async with get_async_db_context(db) as db:
            rows = (
                await db.execute(select(DanaChannel).where(DanaChannel.user_id == user_id).order_by(DanaChannel.created_at))
            ).scalars()
            return [DanaChannelModel.model_validate(row) for row in rows]

    async def get(self, user_id: str, id: str, db: Optional[AsyncSession] = None) -> Optional[DanaChannelModel]:
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(DanaChannel).where(DanaChannel.id == id, DanaChannel.user_id == user_id))
            return DanaChannelModel.model_validate(row) if row else None

    async def get_by_chat(self, user_id: str, chat_id: str, db: Optional[AsyncSession] = None) -> Optional[DanaChannelModel]:
        async with get_async_db_context(db) as db:
            row = await db.scalar(
                select(DanaChannel).where(DanaChannel.chat_id == chat_id, DanaChannel.user_id == user_id)
            )
            return DanaChannelModel.model_validate(row) if row else None

    async def update(self, user_id: str, id: str, changes: dict, db: Optional[AsyncSession] = None) -> Optional[DanaChannelModel]:
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(DanaChannel).where(DanaChannel.id == id, DanaChannel.user_id == user_id))
            if not row:
                return None
            for key, value in changes.items():
                if key not in ('name', 'archived_at'):
                    raise ValueError(f'Cannot change {key}')
                setattr(row, key, value)
            row.updated_at = _now()
            await db.commit()
            return DanaChannelModel.model_validate(row)

    async def delete(self, user_id: str, id: str, db: Optional[AsyncSession] = None) -> bool:
        async with get_async_db_context(db) as db:
            result = await db.execute(delete(DanaChannel).where(DanaChannel.id == id, DanaChannel.user_id == user_id))
            await db.commit()
            return bool(result.rowcount)


DanaChannels = DanaChannelsTable()


class DanaAttentionState(Base):
    """What a person did with an item in Needs attention: snoozed until a time, or dismissed (restorable for
    RESTORE_WINDOW). The item itself stays where it lives (a proposal, a workflow run, a notice); "resolved"
    is never stored here, it is whatever the source says. `item_key` is `<kind>:<id>`."""

    __tablename__ = 'dana_attention_state'

    id = Column(Text, primary_key=True)
    user_id = Column(Text, nullable=False, index=True)
    item_key = Column(Text, nullable=False)
    state = Column(Text, nullable=False)  # snoozed | dismissed
    until = Column(BigInteger, nullable=True)  # ns; snoozed only
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)

    __table_args__ = (UniqueConstraint('user_id', 'item_key', name='uq_dana_attention_state_item'),)


class DanaAttentionStateModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    item_key: str
    state: str
    until: Optional[int] = None
    created_at: int
    updated_at: int


class DanaAttentionStatesTable:
    async def list(self, user_id: str, db: Optional[AsyncSession] = None) -> list[DanaAttentionStateModel]:
        async with get_async_db_context(db) as db:
            rows = (
                await db.execute(select(DanaAttentionState).where(DanaAttentionState.user_id == user_id))
            ).scalars()
            return [DanaAttentionStateModel.model_validate(row) for row in rows]

    async def put(
        self, user_id: str, item_key: str, state: str, until: Optional[int] = None, db: Optional[AsyncSession] = None
    ) -> DanaAttentionStateModel:
        """Sets the state of one item, replacing an earlier one (one row per person and item)."""
        now = _now()
        async with get_async_db_context(db) as db:
            row = await db.scalar(
                select(DanaAttentionState).where(
                    DanaAttentionState.user_id == user_id, DanaAttentionState.item_key == item_key
                )
            )
            if row is None:
                row = DanaAttentionState(
                    id=str(uuid4()), user_id=user_id, item_key=item_key, state=state, until=until, created_at=now, updated_at=now
                )
                db.add(row)
            else:
                row.state, row.until, row.updated_at = state, until, now
            try:
                await db.commit()
            except IntegrityError:
                await db.rollback()
                row = await db.scalar(
                    select(DanaAttentionState).where(
                        DanaAttentionState.user_id == user_id, DanaAttentionState.item_key == item_key
                    )
                )
                if row is None:
                    raise
                row.state, row.until, row.updated_at = state, until, now
                await db.commit()
            return DanaAttentionStateModel.model_validate(row)

    async def clear(self, user_id: str, item_key: str, db: Optional[AsyncSession] = None) -> bool:
        async with get_async_db_context(db) as db:
            result = await db.execute(
                delete(DanaAttentionState).where(
                    DanaAttentionState.user_id == user_id, DanaAttentionState.item_key == item_key
                )
            )
            await db.commit()
            return bool(result.rowcount)

    async def purge(self, user_id: str, *, dismissed_before: int, snoozed_before: int, db: Optional[AsyncSession] = None) -> int:
        """Forgets dismissals older than the restore window and snoozes that ended long ago."""
        async with get_async_db_context(db) as db:
            result = await db.execute(
                delete(DanaAttentionState).where(
                    DanaAttentionState.user_id == user_id,
                    (
                        (DanaAttentionState.state == 'dismissed') & (DanaAttentionState.updated_at < dismissed_before)
                    )
                    | ((DanaAttentionState.state == 'snoozed') & (DanaAttentionState.until < snoozed_before)),
                )
            )
            await db.commit()
            return result.rowcount or 0


DanaAttentionStates = DanaAttentionStatesTable()
