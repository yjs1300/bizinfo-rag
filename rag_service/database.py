"""MariaDB 연결 모듈."""

from collections.abc import Iterator
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor

from rag_service.settings import Settings


class Database:
    """설정을 받아 MariaDB 연결을 호출마다 새로 여는 객체."""

    def __init__(self, settings: Settings) -> None:
        """Database를 만든다.

        Args:
            settings: DB 접속 정보를 담은 설정.
        """
        self._settings = settings

    @contextmanager
    def connect(self) -> Iterator[pymysql.Connection]:
        """연결을 열어 돌려주고, 블록이 끝나면 닫는다.

        Yields:
            `DictCursor`와 utf8mb4를 쓰는 연결.
        """
        connection = pymysql.connect(
            host=self._settings.db_host,
            port=self._settings.db_port,
            user=self._settings.db_user,
            password=self._settings.db_password,
            database=self._settings.db_name,
            charset="utf8mb4",
            cursorclass=DictCursor,
        )
        try:
            yield connection
        finally:
            connection.close()
