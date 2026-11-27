import argparse
import json
import sys
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from coach.wger import WgerClient, WgerCredentials, WgerError
from coach.wger.settings import WgerSettings


class Page(BaseModel):
    count: int = Field(ge=0, strict=True)
    results: list[dict[str, Any]]


class SyncReader(WgerClient):
    def read_all(self, endpoint: str) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        expected: int | None = None
        while True:
            page = Page.model_validate(
                self._request("GET", endpoint, params={"limit": 1000, "offset": len(records)})
            )
            if expected is not None and page.count != expected:
                raise ValueError("O total mudou durante a leitura; repita com o sync estabilizado")
            expected = page.count
            records.extend(page.results)
            if len(records) == expected:
                return records
            if not page.results or len(records) > expected:
                raise ValueError("Paginação incompleta")


def instant(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Informe o fuso no timestamp")
    return parsed.astimezone(UTC)


def select(
    records: list[dict[str, Any]], field: str, since: datetime, until: datetime
) -> list[dict[str, Any]]:
    selected = []
    for record in records:
        UUID(record["id"])
        date = instant(record[field])
        if since <= date < until:
            selected.append(record)
    return selected


def audit(sessions: list[dict[str, Any]], logs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for records, kind, date_field in (
        (sessions, "session", "datetime_start"),
        (logs, "log", "date"),
    ):
        seen_ids: dict[UUID, str] = {}
        seen_events: dict[tuple[Any, ...], str] = {}
        for record in records:
            record_id = record["id"]
            uuid = UUID(record_id)
            if uuid in seen_ids:
                issues.append({"code": f"duplicate_{kind}_id", "ids": [seen_ids[uuid], record_id]})
            seen_ids[uuid] = record_id
            event: tuple[Any, ...] = (instant(record[date_field]),)
            if kind == "log":
                missing = [
                    f for f in ("routine", "slot_entry", "iteration") if record.get(f) is None
                ]
                if missing:
                    issues.append({"code": "orphan_log", "ids": [record_id], "fields": missing})
                event += tuple(
                    record.get(f)
                    for f in ("session", "routine", "slot_entry", "iteration", "exercise")
                )
            if event in seen_events:
                suffix = "start" if kind == "session" else "event"
                issues.append(
                    {
                        "code": f"duplicate_{kind}_{suffix}",
                        "ids": [seen_events[event], record_id],
                    }
                )
            seen_events[event] = record_id
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Confere sessões e logs sincronizados do wger 2.7")
    parser.add_argument("--url", help="URL do wger; padrão: COACH_WGER_URL")
    parser.add_argument("--user", help="Usuário autenticado; padrão: COACH_WGER_USER")
    parser.add_argument("--since", required=True, help="Início incluído, ISO 8601 com fuso")
    parser.add_argument("--until", required=True, help="Fim excluído, ISO 8601 com fuso")
    args = parser.parse_args(argv)
    try:
        since, until = instant(args.since), instant(args.until)
        if until <= since:
            raise ValueError("O fim deve ser posterior ao início")
    except ValueError as exc:
        parser.error(str(exc))

    try:
        settings = WgerSettings()
        url, user = args.url or settings.url, args.user or settings.user
        if not url or not user or settings.password is None:
            parser.error("Defina URL, usuário e COACH_WGER_PASSWORD no ambiente")
        credentials = WgerCredentials(user, settings.password.get_secret_value())
        reader = SyncReader(url, credentials, timeout=settings.timeout_seconds)
        with reader:
            sessions = select(
                reader.read_all("/api/v2/workoutsession/"), "datetime_start", since, until
            )
            logs = select(reader.read_all("/api/v2/workoutlog/"), "date", since, until)
        issues = audit(sessions, logs)
    except (WgerError, ValueError, KeyError, TypeError):
        print(
            "Não foi possível conferir: verifique conexão, credenciais, timestamps e paginação; "
            "repita após estabilizar a sincronização.",
            file=sys.stderr,
        )
        return 2

    print(
        json.dumps(
            {
                "since": args.since,
                "until": args.until,
                "sessions": sessions,
                "logs": logs,
                "issues": issues,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
