"""Web Push (RFC 8030) with VAPID (RFC 8292) and aes128gcm message encryption (RFC 8291, RFC 8188).

Written on `cryptography` and `pyjwt`, which the app already ships, instead of adding pywebpush and its pinned
dependencies. `encrypt` is checked against RFC 8291's Appendix A in backend/tests/test_webpush.py.

Configuration (environment):
    VAPID_PRIVATE_KEY  base64url raw 32-byte P-256 private key (see `generate_vapid_keys`)
    VAPID_SUBJECT      mailto: or https: contact the push services can reach about abuse
"""

import base64
import logging
import os
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit

import aiohttp
import jwt
from cryptography.hazmat.primitives import hashes, hmac, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF, HKDFExpand

log = logging.getLogger(__name__)

RECORD_SIZE = 4096
# A push service keeps an undelivered message this long (seconds) while the phone is offline.
DEFAULT_TTL = 6 * 60 * 60


def b64u_decode(value: str) -> bytes:
    value = ''.join(value.split())
    return base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))


def b64u_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b'=').decode()


def _public_bytes(key: ec.EllipticCurvePublicKey) -> bytes:
    return key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _private_key(raw: bytes) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(raw, 'big'), ec.SECP256R1())


def generate_vapid_keys() -> tuple[str, str]:
    """A new VAPID key pair as (private, public), both base64url."""
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_numbers().private_value.to_bytes(32, 'big')
    return b64u_encode(private), b64u_encode(_public_bytes(key.public_key()))


def vapid_public_key(private_b64: str) -> str:
    return b64u_encode(_public_bytes(_private_key(b64u_decode(private_b64)).public_key()))


def encrypt(
    plaintext: bytes,
    ua_public_b64: str,
    auth_secret_b64: str,
    *,
    salt: Optional[bytes] = None,
    as_private: Optional[bytes] = None,
) -> bytes:
    """The aes128gcm body for one push message (a single record). salt and as_private are for tests only."""
    ua_public_raw = b64u_decode(ua_public_b64)
    auth_secret = b64u_decode(auth_secret_b64)
    if len(ua_public_raw) != 65 or len(auth_secret) != 16:
        raise ValueError('Invalid push subscription keys')
    ua_public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public_raw)

    as_key = _private_key(as_private) if as_private else ec.generate_private_key(ec.SECP256R1())
    as_public_raw = _public_bytes(as_key.public_key())
    salt = salt or os.urandom(16)

    ecdh_secret = as_key.exchange(ec.ECDH(), ua_public)
    key_info = b'WebPush: info\x00' + ua_public_raw + as_public_raw
    ikm = HKDF(algorithm=hashes.SHA256(), length=32, salt=auth_secret, info=key_info).derive(ecdh_secret)
    # HKDF-Extract (HMAC-SHA256 keyed by the salt), then two expands, as RFC 8188 section 2.2 describes.
    extract = hmac.HMAC(salt, hashes.SHA256())
    extract.update(ikm)
    prk = extract.finalize()
    cek = HKDFExpand(algorithm=hashes.SHA256(), length=16, info=b'Content-Encoding: aes128gcm\x00').derive(prk)
    nonce = HKDFExpand(algorithm=hashes.SHA256(), length=12, info=b'Content-Encoding: nonce\x00').derive(prk)

    if len(plaintext) + 1 + 16 > RECORD_SIZE:
        raise ValueError('Push message too large')
    ciphertext = AESGCM(cek).encrypt(nonce, plaintext + b'\x02', None)
    header = salt + RECORD_SIZE.to_bytes(4, 'big') + bytes([len(as_public_raw)]) + as_public_raw
    return header + ciphertext


def vapid_headers(endpoint: str, private_b64: str, subject: str, now: Optional[int] = None) -> dict:
    parts = urlsplit(endpoint)
    claims = {
        'aud': f'{parts.scheme}://{parts.netloc}',
        'exp': (now or int(time.time())) + 12 * 60 * 60,
        'sub': subject,
    }
    key = _private_key(b64u_decode(private_b64))
    token = jwt.encode(claims, key, algorithm='ES256')
    return {'Authorization': f'vapid t={token}, k={vapid_public_key(private_b64)}'}


@dataclass
class PushResult:
    ok: bool
    status: Optional[int] = None
    error: Optional[str] = None
    # The push service says the subscription no longer exists; delete it.
    gone: bool = False


def get_vapid_config() -> Optional[tuple[str, str]]:
    private = os.environ.get('VAPID_PRIVATE_KEY', '').strip()
    subject = os.environ.get('VAPID_SUBJECT', '').strip()
    if not private or not subject:
        return None
    return private, subject


async def send(
    subscription: dict,
    payload: bytes,
    *,
    ttl: int = DEFAULT_TTL,
    urgency: str = 'high',
    topic: Optional[str] = None,
    session: Optional[aiohttp.ClientSession] = None,
) -> PushResult:
    """Send one message to one subscription ({endpoint, p256dh, auth}). Never raises for delivery problems."""
    config = get_vapid_config()
    if not config:
        return PushResult(False, error='Push is not configured on the server')
    endpoint = subscription['endpoint']
    if urlsplit(endpoint).scheme != 'https':
        return PushResult(False, error='Invalid push endpoint', gone=True)
    try:
        body = encrypt(payload, subscription['p256dh'], subscription['auth'])
    except ValueError as error:
        return PushResult(False, error=str(error), gone=True)
    headers = {
        **vapid_headers(endpoint, *config),
        'Content-Encoding': 'aes128gcm',
        'Content-Type': 'application/octet-stream',
        'TTL': str(ttl),
        'Urgency': urgency,
    }
    if topic:
        headers['Topic'] = topic[:32]
    owns_session = session is None
    session = session or aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20), trust_env=True)
    try:
        async with session.post(endpoint, data=body, headers=headers, allow_redirects=False) as response:
            if 200 <= response.status < 300:
                return PushResult(True, response.status)
            detail = (await response.text())[:300]
            return PushResult(
                False,
                response.status,
                error=f'Push service answered {response.status}: {detail}'.strip(),
                gone=response.status in (404, 410),
            )
    except Exception as error:  # network, TLS, timeout
        return PushResult(False, error=f'Could not reach the push service: {type(error).__name__}: {error}'[:300])
    finally:
        if owns_session:
            await session.close()
