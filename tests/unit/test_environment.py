import pytest
from py_common.environment import check_environment, unsafe_settings
from py_common.limits import BodyLimit

GOOD = {
    "ENVIRONMENT": "production",
    "DATABASE_URL": "postgresql+asyncpg://jooya:long-and-random@db:5432/jooya",
    "CORE_CLIENT_SECRET": "long-and-random-too",
    "CORE_API_URL": "http://core-api:8000",
    "KAFKA_BOOTSTRAP": "broker:9092",
    "CORE_ISSUER": "https://core.example.com",
    "JOOYA_WEB_URL": "https://jooya.example.com",
    "JOOYA_API_URL": "https://jooya.example.com",
    "CORS_ORIGINS": "https://jooya.example.com",
}


def test_good_settings_and_development_are_accepted():
    assert unsafe_settings(GOOD) == []
    assert unsafe_settings({"ENVIRONMENT": "development"}) == []


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DATABASE_URL", "postgresql+asyncpg://jooya:jooya@db:5432/jooya"),
        ("DATABASE_URL", ""),
        ("CORE_CLIENT_SECRET", "jooya-api-dev-secret"),
        ("CORE_CLIENT_SECRET", ""),
        ("CORE_CLIENT_SECRET", "x9-short"),
        ("CORE_API_URL", ""),
        ("KAFKA_BOOTSTRAP", ""),
        ("CORE_ISSUER", "http://core.example.com"),
        ("JOOYA_WEB_URL", "https://localhost:3340"),
        ("CORS_ORIGINS", "http://localhost:3340"),
    ],
)
def test_one_bad_setting_stops_the_start_and_its_value_is_not_printed(name, value, monkeypatch, capsys):
    for key, good in {**GOOD, name: value}.items():
        monkeypatch.setenv(key, good)
    with pytest.raises(SystemExit) as stopped:
        check_environment()
    said = capsys.readouterr().err
    assert stopped.value.code == 1 and name in said
    assert not value or value not in said


async def test_a_body_over_the_limit_is_refused_with_or_without_its_length():
    read = []

    async def app(scope, receive, send):
        read.append(await receive())

    sent = []

    async def send(message):
        sent.append(message)

    async def receive():
        return {"type": "http.request", "body": b"x" * 20, "more_body": False}

    limited = BodyLimit(app, limit=10)
    await limited({"type": "http", "headers": [(b"content-length", b"20")]}, receive, send)
    assert sent[0]["status"] == 413 and read == []
    with pytest.raises(Exception, match="too large"):
        await limited({"type": "http", "headers": []}, receive, send)
    assert read == []
