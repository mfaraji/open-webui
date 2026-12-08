"""Web Push subscriptions (one per phone/browser) and the delivery log users see."""

import logging
import time
from typing import Optional
from uuid import uuid4

from open_webui.internal.db import Base, get_async_db_context
from pydantic import BaseModel, ConfigDict
from sqlalchemy import BigInteger, Column, Integer, Text, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)

# A user's devices; more than this is almost certainly stale subscriptions piling up.
MAX_SUBSCRIPTIONS_PER_USER = 10


class PushSubscription(Base):
    __tablename__ = 'push_subscription'

    id = Column(Text, primary_key=True)
    user_id = Column(Text, nullable=False, index=True)
    endpoint = Column(Text, nullable=False, unique=True)
    p256dh = Column(Text, nullable=False)
    auth = Column(Text, nullable=False)
    user_agent = Column(Text, nullable=True)
    last_success_at = Column(BigInteger, nullable=True)
    last_failure_at = Column(BigInteger, nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)


class PushDelivery(Base):
    __tablename__ = 'push_delivery'

    id = Column(Text, primary_key=True)
    user_id = Column(Text, nullable=False)
    kind = Column(Text, nullable=False)  # reminder | test
    dedupe_key = Column(Text, nullable=False, unique=True)
    event_id = Column(Text, nullable=True)
    occurrence_at = Column(BigInteger, nullable=True)  # ns, like calendar_event.start_at
    title = Column(Text, nullable=True)
    status = Column(Text, nullable=False)  # pending | sent | failed | no_device
    error = Column(Text, nullable=True)
    sent = Column(Integer, nullable=False, default=0)
    failed = Column(Integer, nullable=False, default=0)
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)


class PushSubscriptionModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    endpoint: str
    p256dh: str
    auth: str
    user_agent: Optional[str] = None
    last_success_at: Optional[int] = None
    last_failure_at: Optional[int] = None
    last_error: Optional[str] = None
    created_at: int
    updated_at: int


class PushSubscriptionResponse(BaseModel):
    """What a user sees about their own devices: no endpoint or keys."""

    id: str
    user_agent: Optional[str] = None
    created_at: int
    last_success_at: Optional[int] = None
    last_failure_at: Optional[int] = None
    last_error: Optional[str] = None


class PushDeliveryModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    kind: str
    event_id: Optional[str] = None
    occurrence_at: Optional[int] = None
    title: Optional[str] = None
    status: str
    error: Optional[str] = None
    sent: int = 0
    failed: int = 0
    created_at: int
    updated_at: int


class PushDeliveryResponse(BaseModel):
    id: str
    kind: str
    title: Optional[str] = None
    occurrence_at: Optional[int] = None  # unix seconds
    status: str
    error: Optional[str] = None
    created_at: int
    event_id: Optional[str] = None


def delivery_response(model: PushDeliveryModel) -> PushDeliveryResponse:
    return PushDeliveryResponse(
        id=model.id,
        kind=model.kind,
        title=model.title,
        occurrence_at=model.occurrence_at // 1_000_000_000 if model.occurrence_at else None,
        status=model.status,
        error=model.error,
        created_at=model.created_at,
        event_id=model.event_id,
    )


class PushSubscriptionTable:
    async def upsert(
        self, user_id: str, endpoint: str, p256dh: str, auth: str, user_agent: Optional[str], db: Optional[AsyncSession] = None
    ) -> PushSubscriptionModel:
        """Save a device for the user. An endpoint already saved (for anyone) moves to this user: the browser
        that holds it is the one now signed in."""
        now = int(time.time())
        async with get_async_db_context(db) as db:
            row = await db.scalar(select(PushSubscription).where(PushSubscription.endpoint == endpoint))
            if row is None:
                row = PushSubscription(id=str(uuid4()), endpoint=endpoint, created_at=now)
                db.add(row)
            row.user_id = user_id
            row.p256dh = p256dh
            row.auth = auth
            row.user_agent = (user_agent or '')[:300] or None
            row.updated_at = now
            await db.commit()
            await db.refresh(row)
            # Keep the newest MAX_SUBSCRIPTIONS_PER_USER.
            ids = (
                await db.scalars(
                    select(PushSubscription.id)
                    .where(PushSubscription.user_id == user_id)
                    .order_by(PushSubscription.updated_at.desc())
                    .offset(MAX_SUBSCRIPTIONS_PER_USER)
                )
            ).all()
            if ids:
                await db.execute(delete(PushSubscription).where(PushSubscription.id.in_(ids)))
                await db.commit()
            return PushSubscriptionModel.model_validate(row)

    async def get_by_user(self, user_id: str, db: Optional[AsyncSession] = None) -> list[PushSubscriptionModel]:
        async with get_async_db_context(db) as db:
            rows = await db.scalars(
                select(PushSubscription).where(PushSubscription.user_id == user_id).order_by(PushSubscription.created_at)
            )
            return [PushSubscriptionModel.model_validate(row) for row in rows.all()]

    async def delete_by_endpoint(self, user_id: str, endpoint: str, db: Optional[AsyncSession] = None) -> bool:
        async with get_async_db_context(db) as db:
            result = await db.execute(
                delete(PushSubscription).where(PushSubscription.user_id == user_id, PushSubscription.endpoint == endpoint)
            )
            await db.commit()
            return result.rowcount > 0

    async def delete_by_id(self, id: str, db: Optional[AsyncSession] = None) -> None:
        async with get_async_db_context(db) as db:
            await db.execute(delete(PushSubscription).where(PushSubscription.id == id))
            await db.commit()

    async def record_result(self, id: str, ok: bool, error: Optional[str] = None, db: Optional[AsyncSession] = None) -> None:
        now = int(time.time())
        values = {'last_success_at': now, 'last_error': None} if ok else {'last_failure_at': now, 'last_error': error}
        async with get_async_db_context(db) as db:
            await db.execute(update(PushSubscription).where(PushSubscription.id == id).values(**values))
            await db.commit()


class PushDeliveryTable:
    async def claim(
        self,
        user_id: str,
        kind: str,
        dedupe_key: str,
        *,
        title: Optional[str] = None,
        event_id: Optional[str] = None,
        occurrence_at: Optional[int] = None,
        db: Optional[AsyncSession] = None,
    ) -> Optional[str]:
        """Record that this occurrence is being delivered. Returns the delivery id, or None when it already was
        (by an earlier poll, another worker, or before a restart)."""
        now = int(time.time())
        delivery_id = str(uuid4())
        async with get_async_db_context(db) as db:
            db.add(
                PushDelivery(
                    id=delivery_id,
                    user_id=user_id,
                    kind=kind,
                    dedupe_key=dedupe_key,
                    event_id=event_id,
                    occurrence_at=occurrence_at,
                    title=(title or '')[:300] or None,
                    status='pending',
                    created_at=now,
                    updated_at=now,
                )
            )
            try:
                await db.commit()
            except IntegrityError:
                await db.rollback()
                return None
        return delivery_id

    async def finish(
        self, id: str, status: str, *, sent: int = 0, failed: int = 0, error: Optional[str] = None, db: Optional[AsyncSession] = None
    ) -> None:
        async with get_async_db_context(db) as db:
            await db.execute(
                update(PushDelivery)
                .where(PushDelivery.id == id)
                .values(status=status, sent=sent, failed=failed, error=(error or None) and error[:1000], updated_at=int(time.time()))
            )
            await db.commit()

    async def get_by_user(self, user_id: str, limit: int = 50, db: Optional[AsyncSession] = None) -> list[PushDeliveryModel]:
        async with get_async_db_context(db) as db:
            rows = await db.scalars(
                select(PushDelivery)
                .where(PushDelivery.user_id == user_id)
                .order_by(PushDelivery.created_at.desc())
                .limit(max(1, min(limit, 200)))
            )
            return [PushDeliveryModel.model_validate(row) for row in rows.all()]

    async def fail_stale(self, older_than_seconds: int = 10 * 60, db: Optional[AsyncSession] = None) -> None:
        """A delivery still pending after this long was cut off (restart or crash mid-send): show it as failed."""
        async with get_async_db_context(db) as db:
            await db.execute(
                update(PushDelivery)
                .where(PushDelivery.status == 'pending', PushDelivery.created_at < int(time.time()) - older_than_seconds)
                .values(status='failed', error='Interrupted: the server restarted while sending', updated_at=int(time.time()))
            )
            await db.commit()

    async def prune(self, older_than_seconds: int = 90 * 24 * 3600, db: Optional[AsyncSession] = None) -> None:
        async with get_async_db_context(db) as db:
            await db.execute(delete(PushDelivery).where(PushDelivery.created_at < int(time.time()) - older_than_seconds))
            await db.commit()


PushSubscriptions = PushSubscriptionTable()
PushDeliveries = PushDeliveryTable()
