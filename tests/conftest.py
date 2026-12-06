import pytest
from fastapi.testclient import TestClient
from voiceguard.api import create_app
from voiceguard.settings import Settings, Tenant
from voiceguard.trust import signature


@pytest.fixture
def settings(tmp_path):
    return Settings(
        tmp_path / "audit.sqlite",
        {
            "demo": Tenant(token="a" * 32, collector_key="b" * 32),
            "second": Tenant(token="c" * 32, collector_key="d" * 32),
        },
        b"e" * 32,
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), headers={"Authorization": "Bearer " + "a" * 32}) as c:
        yield c


def signed(t):
    return {"trace": t.model_dump(mode="json"), "signature": signature(t, b"b" * 32)}
