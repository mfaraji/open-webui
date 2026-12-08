"""Phone notifications: each user manages only their own devices and sees only their own deliveries.

Mounted at /api/v1/push.
"""

import time
from typing import Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from open_webui.models.push import (
    PushDeliveries,
    PushDeliveryResponse,
    PushSubscriptionResponse,
    PushSubscriptions,
    delivery_response,
)
from open_webui.models.users import UserModel
from open_webui.utils import webpush
from open_webui.utils.auth import get_verified_user
from open_webui.utils.push_notify import notify_user, test_text, user_language
from pydantic import BaseModel, Field

router = APIRouter()


class SubscriptionKeys(BaseModel):
    p256dh: str = Field(..., min_length=80, max_length=120)
    auth: str = Field(..., min_length=16, max_length=32)


class SubscriptionForm(BaseModel):
    endpoint: str = Field(..., min_length=10, max_length=2048)
    keys: SubscriptionKeys
    user_agent: Optional[str] = Field(default=None, max_length=1000)


class EndpointForm(BaseModel):
    endpoint: str = Field(..., min_length=10, max_length=2048)


def _subscription_response(model) -> PushSubscriptionResponse:
    return PushSubscriptionResponse(**model.model_dump(include=set(PushSubscriptionResponse.model_fields)))


@router.get('/config')
async def get_config(user: UserModel = Depends(get_verified_user)):
    config = webpush.get_vapid_config()
    return {'enabled': bool(config), 'public_key': webpush.vapid_public_key(config[0]) if config else None}


@router.post('/subscriptions', response_model=PushSubscriptionResponse)
async def save_subscription(form: SubscriptionForm, user: UserModel = Depends(get_verified_user)):
    if not webpush.get_vapid_config():
        raise HTTPException(503, 'Phone notifications are not configured on this server')
    if urlsplit(form.endpoint).scheme != 'https':
        raise HTTPException(400, 'Invalid push endpoint')
    try:
        webpush.encrypt(b'', form.keys.p256dh, form.keys.auth)
    except Exception:
        raise HTTPException(400, 'Invalid push subscription keys')
    saved = await PushSubscriptions.upsert(user.id, form.endpoint, form.keys.p256dh, form.keys.auth, form.user_agent)
    return _subscription_response(saved)


@router.delete('/subscriptions')
async def delete_subscription(form: EndpointForm, user: UserModel = Depends(get_verified_user)):
    await PushSubscriptions.delete_by_endpoint(user.id, form.endpoint)
    return {'ok': True}


@router.get('/subscriptions', response_model=list[PushSubscriptionResponse])
async def list_subscriptions(user: UserModel = Depends(get_verified_user)):
    return [_subscription_response(s) for s in await PushSubscriptions.get_by_user(user.id)]


@router.post('/test')
async def send_test(user: UserModel = Depends(get_verified_user)):
    if not webpush.get_vapid_config():
        raise HTTPException(503, 'Phone notifications are not configured on this server')
    title, body = test_text(user_language(user))
    result = await notify_user(
        user,
        kind='test',
        dedupe_key=f'test:{user.id}:{time.time_ns()}',
        title=title,
        body=body,
        tag='dana-test',
        log_title=title,
    )
    return {'sent': result['sent'], 'failed': result['failed'], 'no_device': result['status'] == 'no_device'}


@router.get('/deliveries', response_model=list[PushDeliveryResponse])
async def list_deliveries(limit: int = 50, user: UserModel = Depends(get_verified_user)):
    return [delivery_response(d) for d in await PushDeliveries.get_by_user(user.id, limit=limit)]
