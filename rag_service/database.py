"""MariaDB 연결 모듈."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor

from rag_service.settings import Settings


class Database:
    """설정을 받아 스레드마다 MariaDB 연결 하나를 재사용하는 객체.

    PyMySQL 연결은 스레드 간에 공유할 수 없으므로 `threading.local`로 스레드별
    연결을 유지한다. 연결은 `close()`가 닫는다.
    """

    def __init__(self, settings: Settings) -> None:
        """Database를 만든다.

        Args:
            settings: DB 접속 정보를 담은 설정.
        """
        self._settings = settings
        self._local = threading.local()
        self._opened: list[tuple[threading.Thread, pymysql.Connection]] = []
        self._lock = threading.Lock()

    @contextmanager
    def connect(self) -> Iterator[pymysql.Connection]:
        """현재 스레드의 연결을 돌려준다. 블록이 끝나도 닫지 않는다.

        넘기기 전에 `ping`으로 확인하고, 끊긴 연결은 새로 열어 되살린다.
        (PyMySQL의 `ping(reconnect=True)`는 폐지 예정이라 쓰지 않는다.)

        Yields:
            `DictCursor`와 utf8mb4를 쓰고 autocommit인 연결.

        Raises:
            pymysql.MySQLError: 연결하거나 되살리지 못하면 그대로 올린다.
        """
        connection: pymysql.Connection | None = getattr(self._local, "connection", None)
        if connection is None or not self._is_alive(connection):
            connection = self._open()
            self._local.connection = connection
        yield connection

    def close(self) -> None:
        """이 Database가 연 모든 스레드의 연결을 닫는다."""
        with self._lock:
            opened, self._opened = self._opened, []
        for _, connection in opened:
            connection.close()

    @staticmethod
    def _is_alive(connection: pymysql.Connection) -> bool:
        """연결이 열려 있고 서버가 응답하면 True."""
        if not connection.open:
            return False
        try:
            connection.ping(reconnect=False)
        except pymysql.MySQLError:
            connection.close()
            return False
        return True

    def _open(self) -> pymysql.Connection:
        """새 연결을 열어 닫을 목록에 기록한다."""
        connection = pymysql.connect(
            host=self._settings.db_host,
            port=self._settings.db_port,
            user=self._settings.db_user,
            password=self._settings.db_password,
            database=self._settings.db_name,
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=True,
        )
        with self._lock:
            self._release_dead_threads()
            self._opened.append((threading.current_thread(), connection))
        return connection

    def _release_dead_threads(self) -> None:
        """끝난 스레드가 연 연결을 닫고 목록에서 뺀다. 잠금을 잡은 채 호출한다.

        단명 스레드(예: 그래프 툴 실행 스레드)의 연결이 `close()`까지 쌓이지 않게,
        새 연결을 열 때마다 정리한다. 살아 있는 스레드는 연결 하나를 계속 쓴다.
        """
        alive: list[tuple[threading.Thread, pymysql.Connection]] = []
        for thread, connection in self._opened:
            if thread.is_alive() and connection.open:
                alive.append((thread, connection))
            else:
                connection.close()
        self._opened = alive
