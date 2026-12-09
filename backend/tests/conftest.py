import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone
import uuid
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app import create_app  # noqa: E402


@pytest.fixture(scope="session")
def ec_keypair():
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()
    return private_key, public_key


@pytest.fixture(scope="session")
def other_ec_private_key():
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture()
def app():
    return create_app(
        {
            "TESTING": True,
            "SUPABASE_URL": "https://testproj.supabase.co",
            "SUPABASE_ANON_KEY": "test-anon-key",
            "SUPABASE_JWT_ISSUER": "https://testproj.supabase.co/auth/v1",
            "SUPABASE_JWT_AUDIENCE": "authenticated",
            "SUPABASE_JWKS_URL": "https://testproj.supabase.co/auth/v1/.well-known/jwks.json",
            "CORS_ALLOWED_ORIGINS": ["http://localhost:5173"],
        }
    )


@pytest.fixture()
def client(app):
    return app.test_client()


def make_es256_token(
    private_key,
    *,
    sub: str | None = None,
    iss: str = "https://testproj.supabase.co/auth/v1",
    aud: str = "authenticated",
    exp_delta_minutes: int = 30,
    email: str = "alice@example.com",
    email_verified: bool = True,
    kid: str = "test-kid-1",
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub or str(uuid.uuid4()),
        "iss": iss,
        "aud": aud,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=exp_delta_minutes)).timestamp()),
        "email": email,
        "role": "authenticated",
        "user_metadata": {"full_name": "Alice Tester", "email_verified": email_verified},
    }
    return jwt.encode(payload, private_key, algorithm="ES256", headers={"kid": kid})
