"""Dana: what a person lets their agent do with each connected app.

One row per person, app and capability (see utils/dana_policy.py for the scopes and modes). No row means the
default, so nothing here can loosen what a person never chose.
"""

import time
from typing import Optional
from uuid import uuid4

from open_webui.internal.db import Base, get_async_db_context
from pydantic import BaseModel, ConfigDict
from sqlalchemy import BigInteger, Column, Text, UniqueConstraint, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

MAX_ROWS_PER_USER = 300


class DanaIntegrationPolicy(Base):
    __tablename__ = 'dana_integration_policy'

    id = Column(Text, primary_key=True)
    user_id = Column(Text, nullable=False, index=True)
    server_id = Column(Text, nullable=False)  # the connection's id, or 'builtin'
    scope = Column(Text, nullable=False)  # read | change | tool:<name> | web_search
    mode = Column(Text, nullable=False)  # allow | ask | never
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)

    __table_args__ = (UniqueConstraint('user_id', 'server_id', 'scope', name='uq_dana_integration_policy'),)


class DanaIntegrationPolicyModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    server_id: str
    scope: str
    mode: str
    created_at: int
    updated_at: int


class DanaIntegrationPoliciesTable:
    async def list(self, user_id: str, db: Optional[AsyncSession] = None) -> list[DanaIntegrationPolicyModel]:
        async with get_async_db_context(db) as db:
            rows = (
                await db.execute(select(DanaIntegrationPolicy).where(DanaIntegrationPolicy.user_id == user_id))
            ).scalars()
            return [DanaIntegrationPolicyModel.model_validate(row) for row in rows]

    async def put(
        self, user_id: str, server_id: str, scope: str, mode: str, db: Optional[AsyncSession] = None
    ) -> DanaIntegrationPolicyModel:
        now = time.time_ns()
        async with get_async_db_context(db) as db:

            async def current():
                return await db.scalar(
                    select(DanaIntegrationPolicy).where(
                        DanaIntegrationPolicy.user_id == user_id,
                        DanaIntegrationPolicy.server_id == server_id,
                        DanaIntegrationPolicy.scope == scope,
                    )
                )

            row = await current()
            if row is None:
                count = await db.scalar(
                    select(func.count()).select_from(DanaIntegrationPolicy).where(DanaIntegrationPolicy.user_id == user_id)
                )
                if (count or 0) >= MAX_ROWS_PER_USER:
                    raise ValueError('Too many saved permissions; reset some first')
                row = DanaIntegrationPolicy(
                    id=str(uuid4()), user_id=user_id, server_id=server_id, scope=scope, mode=mode, created_at=now, updated_at=now
                )
                db.add(row)
            else:
                row.mode, row.updated_at = mode, now
            try:
                await db.commit()
            except IntegrityError:
                await db.rollback()
                row = await current()
                if row is None:
                    raise
                row.mode, row.updated_at = mode, now
                await db.commit()
            return DanaIntegrationPolicyModel.model_validate(row)

    async def clear(self, user_id: str, server_id: str, scope: str, db: Optional[AsyncSession] = None) -> bool:
        async with get_async_db_context(db) as db:
            result = await db.execute(
                delete(DanaIntegrationPolicy).where(
                    DanaIntegrationPolicy.user_id == user_id,
                    DanaIntegrationPolicy.server_id == server_id,
                    DanaIntegrationPolicy.scope == scope,
                )
            )
            await db.commit()
            return bool(result.rowcount)


DanaIntegrationPolicies = DanaIntegrationPoliciesTable()
