"""Web Push encryption and VAPID headers. The encryption vector is RFC 8291 Appendix A, verbatim."""

import importlib.util
import json
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

spec = importlib.util.spec_from_file_location(
    'webpush', Path(__file__).resolve().parents[1] / 'open_webui' / 'utils' / 'webpush.py'
)
webpush = importlib.util.module_from_spec(spec)
spec.loader.exec_module(webpush)
d = webpush.b64u_decode

UA_PUBLIC = 'BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcx aOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4'
AUTH = 'BTBZMqHH6r4Tts7J_aSIgg'
AS_PRIVATE = 'yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw'
SALT = 'DGv6ra1nlYgDCS1FRnbzlw'
HEADER = (
    'DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z 9KsN6nGRTbVYI_c7VJSPQTBtkgcy27ml'
    'mlMoZIIgDll6e3vCYLocInmYWAmS6Tlz AC8wEqKK6PBru3jl7A8'
)
CIPHERTEXT = '8pfeW0KbunFT06SuDKoJH9Ql87S1QUrd irN6GcG7sFz1y1sqLgVi1VhjVkHsUoEs bI_0LpXMuGvnzQ'


def test_rfc8291_appendix_a():
    body = webpush.encrypt(
        b'When I grow up, I want to be a watermelon', UA_PUBLIC, AUTH, salt=d(SALT), as_private=d(AS_PRIVATE)
    )
    assert body == d(HEADER) + d(CIPHERTEXT)


def test_random_salt_and_key_each_time():
    a = webpush.encrypt(b'x', UA_PUBLIC, AUTH)
    b = webpush.encrypt(b'x', UA_PUBLIC, AUTH)
    assert a[:16] != b[:16] and a[21:86] != b[21:86]


def test_rejects_bad_keys():
    for ua, auth in ((UA_PUBLIC[:20], AUTH), (UA_PUBLIC, AUTH[:8])):
        try:
            webpush.encrypt(b'x', ua, auth)
        except ValueError:
            continue
        raise AssertionError('accepted invalid keys')


def test_vapid_header_is_a_valid_es256_token_for_the_push_origin():
    private, public = webpush.generate_vapid_keys()
    assert webpush.vapid_public_key(private) == public
    header = webpush.vapid_headers('https://fcm.googleapis.com/fcm/send/abc', private, 'mailto:a@example.com', now=1000)
    token = header['Authorization'].split('t=')[1].split(',')[0]
    assert header['Authorization'].endswith(f'k={public}')
    key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), d(public))
    claims = jwt.decode(token, key, algorithms=['ES256'], audience='https://fcm.googleapis.com', options={'verify_exp': False})
    assert claims == {'aud': 'https://fcm.googleapis.com', 'exp': 1000 + 12 * 3600, 'sub': 'mailto:a@example.com'}
    json.dumps(claims)
