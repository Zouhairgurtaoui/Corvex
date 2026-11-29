"""Reusable explicit SQLite transaction lifetime; rollback is the default on context exit."""

import sqlite3
from types import TracebackType
from typing import Self

from corvex.infrastructure.sqlite.database import SQLiteDatabase


class SQLiteTransaction:
    def __init__(self, database: SQLiteDatabase, *, read_only: bool = False) -> None:
        self._database = database
        self._read_only = read_only
        self._connection: sqlite3.Connection | None = None

    def __enter__(self) -> Self:
        if self._connection is not None:
            raise RuntimeError("Transaction is already open")
        connection = self._database.connect(read_only=self._read_only)
        try:
            connection.execute("BEGIN" if self._read_only else "BEGIN IMMEDIATE")
        except BaseException:
            connection.close()
            raise
        self._connection = connection
        return self

    @property
    def connection(self) -> sqlite3.Connection:
        if self._connection is None or not self._connection.in_transaction:
            raise RuntimeError("An active transaction is required")
        return self._connection

    def commit(self) -> None:
        self.connection.commit()

    def rollback(self) -> None:
        if self._connection is None:
            raise RuntimeError("Transaction is not open")
        self._connection.rollback()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        connection = self._connection
        if connection is None:
            return
        try:
            connection.rollback()
        finally:
            connection.close()
            self._connection = None
