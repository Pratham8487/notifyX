"""Tests for tests/helpers.py: layer detection and the Redis isolation guard."""

import pytest
import redis

from tests.helpers import TESTS_DIR, assert_test_redis_db, flush_test_redis, layer_of


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        (("unit", "test_x.py"), "unit"),
        (("api", "test_x.py"), "api"),
        (("api", "nested", "test_x.py"), "api"),
        (("conftest.py",), None),
    ],
)
def test_layer_of_returns_first_folder_under_tests(parts, expected):
    assert layer_of(TESTS_DIR.joinpath(*parts)) == expected


def test_layer_of_is_none_outside_the_tests_folder():
    assert layer_of(TESTS_DIR.parent / "manage.py") is None


@pytest.mark.parametrize(
    ("url", "expected_db"),
    [
        ("redis://localhost:6379/10", 10),
        ("redis://localhost:6379/12", 12),
        ("redis://localhost:6379?db=11", 11),
    ],
)
def test_assert_test_redis_db_accepts_test_databases(url, expected_db):
    assert assert_test_redis_db(url) == expected_db


@pytest.mark.parametrize(
    "url",
    [
        "redis://localhost:6379/0",
        "redis://localhost:6379/9",
        "redis://localhost:6379",  # no db in the URL means db 0
    ],
)
def test_assert_test_redis_db_refuses_development_databases(url):
    with pytest.raises(RuntimeError, match="Refusing"):
        assert_test_redis_db(url)


def test_flush_test_redis_flushes_nothing_when_any_url_is_unsafe(mocker):
    flushdb = mocker.patch.object(redis.Redis, "flushdb", autospec=True)

    with pytest.raises(RuntimeError):
        flush_test_redis("redis://localhost:6379/10", "redis://localhost:6379/1")

    flushdb.assert_not_called()


def test_flush_test_redis_flushes_every_given_test_database(mocker):
    flushdb = mocker.patch.object(redis.Redis, "flushdb", autospec=True)

    flush_test_redis("redis://localhost:6379/10", "redis://localhost:6379/11")

    flushed = [call.args[0].connection_pool.connection_kwargs["db"] for call in flushdb.mock_calls]
    assert flushed == [10, 11]
