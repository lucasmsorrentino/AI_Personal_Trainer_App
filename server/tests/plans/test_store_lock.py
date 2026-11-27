"""O lock do aprovar não esconde o erro que já está subindo (SqlPlanStore.lock).

Com o Postgres fora no meio de uma aprovação, a liberação do ``pg_advisory_lock`` também
falha. O erro original — o ``ApprovalFailed`` com o relato da antecipação e o caminho de
volta — precisa chegar ao CLI, mesmo que a limpeza da sessão (rollback, close) também
falhe. A conexão que ainda detém o lock não volta ao pool: ela é descartada e o lock cai
com ela. Sem erro subindo, a falha da liberação continua visível.
"""

from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from coach.plans.store import SqlPlanStore


class _Result:
    def __init__(self, value: Any) -> None:
        self._value = value

    def scalar_one(self) -> Any:
        return self._value


class _Connection:
    """A conexão física: o advisory lock é dela, não da sessão."""

    def __init__(self) -> None:
        self.holds_lock = False


class _Session:
    """Sessão dublada na fronteira do banco, com o ciclo de vida da ``Session`` real.

    ``close`` desfaz a transação aberta (o rollback da ``Session`` real) e devolve a
    conexão ao pool; ``invalidate`` descarta a conexão (vai para ``discarded``), e o
    Postgres solta o lock dela. ``fail_on`` diz quais passos caem com o banco fora:
    ``unlock``, ``commit``, ``invalidate``, ``rollback`` e ``close`` — este último cai
    mesmo depois de uma invalidação bem-sucedida.
    """

    def __init__(self, *, fail_on: frozenset[str] = frozenset()) -> None:
        self.fail_on = fail_on
        self.connection: _Connection | None = _Connection()
        self.pool: list[_Connection] = []
        self.discarded: list[_Connection] = []
        self.statements: list[str] = []

    def __enter__(self) -> "_Session":
        return self

    def __exit__(self, *exc: object) -> bool:
        self.close()
        return False

    def _step(self, step: str) -> None:
        if step in self.fail_on:
            raise OperationalError(f"falha em {step}", None, Exception("o banco caiu"))

    def execute(self, statement: Any, params: Any = None) -> _Result:
        sql = str(statement)
        self.statements.append(sql)
        assert self.connection is not None, "comando numa sessão sem conexão"
        if "pg_try_advisory_lock" in sql:
            self.connection.holds_lock = True
            return _Result(True)
        if "pg_advisory_unlock" in sql:
            self._step("unlock")
            self.connection.holds_lock = False
            return _Result(True)
        raise AssertionError(f"comando inesperado: {sql}")

    def commit(self) -> None:
        self._step("commit")

    def invalidate(self) -> None:
        self._step("invalidate")
        assert self.connection is not None, "invalidate numa sessão sem conexão"
        self.discarded.append(self.connection)
        self.connection = None

    def close(self) -> None:
        if self.connection is not None:
            self._step("rollback")
        self._step("close")
        if self.connection is not None:
            self.pool.append(self.connection)
            self.connection = None


class _Relato(Exception):
    """O erro que a aprovação levanta de dentro do lock (no produto, o ApprovalFailed)."""


_RELATO = "antecipada para 25/11/2026; volte para 27/12/2026"


def _ids(fail_on: frozenset[str]) -> str:
    return "-".join(sorted(fail_on))


def _store(session: _Session) -> SqlPlanStore:
    return SqlPlanStore(lambda: session)  # type: ignore[arg-type]


def test_an_error_inside_the_lock_survives_a_failed_unlock() -> None:
    session = _Session(fail_on=frozenset({"unlock"}))
    with pytest.raises(_Relato, match=_RELATO), _store(session).lock():
        raise _Relato(_RELATO)
    assert any("pg_advisory_unlock" in sql for sql in session.statements)


@pytest.mark.parametrize(
    "fail_on",
    [
        frozenset({"rollback"}),
        frozenset({"close"}),
        frozenset({"unlock", "rollback"}),
        frozenset({"unlock", "invalidate", "close"}),
        frozenset({"commit", "invalidate", "rollback"}),
    ],
    ids=_ids,
)
def test_an_error_inside_the_lock_survives_a_failed_cleanup(fail_on: frozenset[str]) -> None:
    session = _Session(fail_on=fail_on)
    with pytest.raises(_Relato, match=_RELATO), _store(session).lock():
        raise _Relato(_RELATO)


@pytest.mark.parametrize(
    "fail_on",
    [frozenset({"unlock"}), frozenset({"commit"}), frozenset({"unlock", "close"})],
    ids=_ids,
)
def test_a_failed_release_discards_the_connection_instead_of_pooling_it(
    fail_on: frozenset[str],
) -> None:
    session = _Session(fail_on=fail_on)
    locked = session.connection
    with pytest.raises(_Relato, match=_RELATO), _store(session).lock():
        raise _Relato(_RELATO)
    # a conexão que tomou o lock foi descartada (o lock cai com ela), não devolvida
    assert session.discarded == [locked]
    assert session.pool == []


def test_a_close_failing_after_the_discard_keeps_the_report_and_the_discard() -> None:
    # O close() cai mesmo depois de invalidate dar certo: o relato original sobe intacto
    # e a conexão com o lock já tinha sido descartada antes do fechamento falhar.
    session = _Session(fail_on=frozenset({"unlock", "close"}))
    locked = session.connection
    with pytest.raises(_Relato, match=_RELATO) as raised, _store(session).lock():
        raise _Relato(_RELATO)
    assert str(raised.value) == _RELATO
    assert session.discarded == [locked]
    assert session.pool == []


def test_a_clean_release_returns_the_connection_without_the_lock() -> None:
    session = _Session()
    with _store(session).lock():
        pass
    assert [connection.holds_lock for connection in session.pool] == [False]
    assert session.discarded == []


def test_a_failed_unlock_without_an_error_inside_still_raises() -> None:
    session = _Session(fail_on=frozenset({"unlock"}))
    locked = session.connection
    with pytest.raises(OperationalError, match="falha em unlock"), _store(session).lock():
        pass
    assert session.discarded == [locked]
    assert session.pool == []


@pytest.mark.parametrize(
    ("fail_on", "reported"),
    [
        (frozenset({"commit"}), "commit"),
        (frozenset({"unlock", "close"}), "unlock"),
        (frozenset({"unlock", "invalidate", "close"}), "unlock"),
    ],
    ids=["commit", "unlock-close", "unlock-invalidate-close"],
)
def test_a_failed_release_without_an_error_inside_raises_the_release_error(
    fail_on: frozenset[str], reported: str
) -> None:
    session = _Session(fail_on=fail_on)
    with pytest.raises(OperationalError, match=f"falha em {reported}"), _store(session).lock():
        pass
    assert session.pool == []
