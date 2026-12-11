"""Database 연결 재사용 테스트. 로컬 MariaDB가 필요하다."""

import threading

import pymysql
import pytest

from rag_service.database import Database
from rag_service.settings import Settings


def _connection_in_thread(database: Database) -> pymysql.Connection:
    """다른 스레드에서 `connect()`로 받은 연결 객체를 돌려준다."""
    holder: list[pymysql.Connection] = []

    def work() -> None:
        """스레드 본문: 연결을 받아 보관한다."""
        with database.connect() as connection:
            holder.append(connection)

    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    return holder[0]


@pytest.mark.db
def test_same_thread_reuses_connection() -> None:
    """같은 스레드에서는 같은 연결 객체를 쓴다."""
    database = Database(Settings.from_env())
    try:
        with database.connect() as first:
            pass
        with database.connect() as second:
            pass
        assert first is second
        assert second.open
    finally:
        database.close()


@pytest.mark.db
def test_other_thread_gets_other_connection() -> None:
    """다른 스레드는 다른 연결 객체를 쓴다."""
    database = Database(Settings.from_env())
    try:
        with database.connect() as main_connection:
            pass
        other = _connection_in_thread(database)
        assert other is not main_connection
    finally:
        database.close()


@pytest.mark.db
def test_close_closes_all_and_reconnects() -> None:
    """`close()`는 모든 스레드의 연결을 닫고, 이후 `connect()`는 새로 연다."""
    database = Database(Settings.from_env())
    with database.connect() as old:
        pass
    other = _connection_in_thread(database)
    database.close()
    assert not old.open
    assert not other.open
    with database.connect() as new:
        assert new is not old
        assert new.open
    database.close()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
