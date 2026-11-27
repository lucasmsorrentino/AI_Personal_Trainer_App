"""CLI do Coach: script ``coach`` declarado no ``pyproject.toml``.

Na F1 o grupo ``plano`` opera o ciclo do mesociclo (P-09, opção a): gerar,
mostrar, aprovar e rejeitar, sempre dentro do container do Coach. O grupo
``progresso`` mostra o resumo do progresso no plano em vigor (T-071). A
lógica fica em :mod:`coach.plans` e :mod:`coach.progress`; aqui é só a linha
de comando, as mensagens em PT-BR e os códigos de saída (0 sucesso, 1 recusa
ou falha de negócio).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn
from uuid import UUID

import coach

if TYPE_CHECKING:
    from coach.catalog import Catalog
    from coach.plans.store import SqlPlanStore
    from coach.wger import WgerClient


def main(argv: list[str] | None = None) -> None:
    """Ponto de entrada do script ``coach``."""
    parser = argparse.ArgumentParser(prog="coach", description="Coach do AI Personal Trainer.")
    parser.add_argument("--version", action="version", version=f"coach {coach.__version__}")
    subcommands = parser.add_subparsers(dest="command", metavar="comando", required=False)
    plan_parser = subcommands.add_parser("plano", help="operações de plano de treino")
    plan_subparsers = plan_parser.add_subparsers(dest="subcommand", metavar="subcomando")

    generate_parser = plan_subparsers.add_parser(
        "gerar", help="gera uma proposta de mesociclo com a IA"
    )
    generate_parser.add_argument(
        "--perfil", dest="profile", metavar="CAMINHO", help="profile.yaml (padrão do Coach)"
    )
    generate_parser.add_argument(
        "--catalogo", dest="catalog", metavar="CAMINHO", help="catálogo (padrão do Coach)"
    )
    generate_parser.set_defaults(handler=_handle_plan_generate)

    show_parser = plan_subparsers.add_parser(
        "mostrar", help="mostra o plano da versão em Markdown"
    )
    show_parser.add_argument("id", help="id da versão impresso por «coach plano gerar»")
    show_parser.add_argument(
        "--catalogo", dest="catalog", metavar="CAMINHO", help="catálogo (padrão do Coach)"
    )
    show_parser.set_defaults(handler=_handle_plan_show)

    approve_parser = plan_subparsers.add_parser(
        "aprovar", help="cria a rotina nova no wger (só versão proposta)"
    )
    approve_parser.add_argument("id", help="id da versão proposta")
    approve_parser.add_argument(
        "--inicio",
        dest="start",
        metavar="AAAA-MM-DD",
        help="primeiro dia do mesociclo (padrão: amanhã)",
    )
    approve_parser.add_argument(
        "--catalogo", dest="catalog", metavar="CAMINHO", help="catálogo (padrão do Coach)"
    )
    approve_parser.set_defaults(handler=_handle_plan_approve)

    reject_parser = plan_subparsers.add_parser(
        "rejeitar", help="recusa a proposta, gravando o motivo"
    )
    reject_parser.add_argument("id", help="id da versão proposta")
    reject_parser.add_argument(
        "--motivo",
        dest="reason",
        metavar="MOTIVO",
        required=True,
        help="por que a proposta foi recusada",
    )
    reject_parser.set_defaults(handler=_handle_plan_reject)

    progress_parser = subcommands.add_parser(
        "progresso", help="resumo do progresso no plano em vigor"
    )
    progress_subparsers = progress_parser.add_subparsers(dest="subcommand", metavar="subcomando")
    progress_show_parser = progress_subparsers.add_parser(
        "mostrar", help="imprime o texto exato que a IA recebe"
    )
    progress_show_parser.add_argument(
        "--catalogo", dest="catalog", metavar="CAMINHO", help="catálogo (padrão do Coach)"
    )
    progress_show_parser.set_defaults(handler=_handle_progress_show)

    duration_parser = subcommands.add_parser(
        "duracao", help="mede a duração real dos treinos contra a estimada"
    )
    duration_subparsers = duration_parser.add_subparsers(
        dest="subcommand", metavar="subcomando"
    )
    duration_measure_parser = duration_subparsers.add_parser(
        "medir", help="duração real por treino e por bloco, e as medianas, na rotina atual"
    )
    duration_measure_parser.set_defaults(handler=_handle_duration_measure)

    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is not None:
        handler(args)
    elif getattr(args, "command", None) == "plano":
        plan_parser.print_help()
    elif getattr(args, "command", None) == "progresso":
        progress_parser.print_help()
    elif getattr(args, "command", None) == "duracao":
        duration_parser.print_help()


def _handle_plan_generate(args: argparse.Namespace) -> None:
    """``coach plano gerar``: perfil + catálogo → versão de plano."""
    from coach.catalog import CatalogError, load_catalog
    from coach.db.session import build_engine, build_session_factory
    from coach.plans import generate_plan
    from coach.plans.approve import PlanError
    from coach.plans.store import SqlPlanStore
    from coach.profile.loader import ProfileLoadError, load_profile
    from coach.settings import Settings

    settings = Settings()
    profile_path = Path(args.profile) if args.profile else Path(settings.profile_path)
    catalog_path = Path(args.catalog) if args.catalog else Path(settings.catalog_path)
    try:
        yaml_text = profile_path.read_text(encoding="utf-8")
        profile = load_profile(profile_path)
        catalog = load_catalog(catalog_path)
    except (OSError, ProfileLoadError, CatalogError) as error:
        _fail(f"não consegui carregar perfil ou catálogo: {error}")
    try:
        store = SqlPlanStore(build_session_factory(build_engine()))
    except ValueError as error:
        _fail(str(error))

    try:
        result = generate_plan(
            profile,
            catalog,
            store=store,
            yaml_text=yaml_text,
            litellm_config=Path(settings.litellm_config),
        )
    except PlanError as error:
        _fail(str(error))
    print(f"Versão {result.version_id}")
    print(result.summary)
    if not result.ok:
        _fail("a versão ficou como «falhou»; gere de novo quando quiser")


def _handle_plan_show(args: argparse.Namespace) -> None:
    """``coach plano mostrar <id>``: o plano da versão em Markdown + «Avisos»."""
    from coach.catalog import CatalogError, load_catalog
    from coach.db.session import build_engine, build_session_factory
    from coach.plans import show_version
    from coach.plans.store import SqlPlanStore, VersionNotFound
    from coach.settings import Settings

    version_id = _parse_uuid(args.id)
    settings = Settings()
    catalog_path = Path(args.catalog) if args.catalog else Path(settings.catalog_path)
    try:
        store = SqlPlanStore(build_session_factory(build_engine()))
    except ValueError as error:
        _fail(str(error))
    try:
        version = store.get_version(version_id)
    except VersionNotFound:
        _fail(f"a versão {version_id} não existe; veja o id impresso por «coach plano gerar»")
    if version.plan is None:
        _fail(f"a versão {version_id} não tem plano (status «{version.status}»)")
    try:
        catalog = load_catalog(catalog_path)
    except (OSError, CatalogError) as error:
        _fail(f"não consegui carregar o catálogo: {error}")
    print(show_version(version, catalog, store=store))


def _handle_plan_approve(args: argparse.Namespace) -> None:
    """``coach plano aprovar <id> [--inicio] [--catalogo]``: cria a rotina nova no wger."""
    from coach.catalog import CatalogError, load_catalog
    from coach.db.session import build_engine, build_session_factory
    from coach.plans import approve_plan
    from coach.plans.approve import ApprovalFailed, PlanError
    from coach.plans.store import SqlPlanStore
    from coach.settings import Settings
    from coach.wger import SqlSnapshotRepository, WgerClient
    from coach.wger.errors import WgerError

    version_id = _parse_uuid(args.id)
    start_date = _parse_date(args.start) if args.start else None
    catalog_path = Path(args.catalog) if args.catalog else Path(Settings().catalog_path)
    try:
        catalog = load_catalog(catalog_path)
    except (OSError, CatalogError) as error:
        _fail(f"não consegui carregar o catálogo: {error}")
    try:
        session_factory = build_session_factory(build_engine())
    except ValueError as error:
        _fail(str(error))
    try:
        wger = WgerClient.from_settings(snapshots=SqlSnapshotRepository(session_factory))
    except ValueError as error:
        _fail(str(error))
    try:
        with wger:
            result = approve_plan(
                version_id,
                wger=wger,
                store=SqlPlanStore(session_factory),
                catalog=catalog,
                start=start_date,
            )
    except PlanError as error:
        _fail(str(error))
    except ApprovalFailed as error:
        _fail(str(error))
    except WgerError as error:
        _fail(f"o wger respondeu com erro antes da primeira escrita: {error}")
    if result.ended_early is not None:
        print(
            f"A rotina «{result.ended_early.name}» passou a terminar em "
            f"{result.ended_early.end:%d/%m/%Y}."
        )
    print(
        f"Mesociclo {result.number} aprovado: rotina {result.routine_id} no wger, de "
        f"{result.start:%d/%m/%Y} a {result.end:%d/%m/%Y}. A versão anterior foi encerrada."
    )


def _handle_plan_reject(args: argparse.Namespace) -> None:
    """``coach plano rejeitar <id> --motivo``: recusa a proposta."""
    from coach.db.session import build_engine, build_session_factory
    from coach.plans import reject_plan
    from coach.plans.approve import PlanError
    from coach.plans.store import SqlPlanStore

    version_id = _parse_uuid(args.id)
    try:
        store = SqlPlanStore(build_session_factory(build_engine()))
    except ValueError as error:
        _fail(str(error))
    try:
        reject_plan(version_id, args.reason, store=store)
    except PlanError as error:
        _fail(str(error))
    print("Versão rejeitada; o motivo ficou gravado no histórico.")


def _handle_progress_show(args: argparse.Namespace) -> None:
    """``coach progresso mostrar``: imprime o texto que a IA vai receber."""
    from coach.progress import active_progress_text
    from coach.wger.errors import WgerError

    wger, store, catalog = _progress_dependencies(args.catalog)
    try:
        with wger:
            print(active_progress_text(wger, store, catalog))
    except WgerError as error:
        _fail(f"o wger respondeu com erro: {error}")


def _progress_dependencies(
    catalog_arg: str | None,
) -> tuple[WgerClient, SqlPlanStore, Catalog]:
    """Fiação do ``coach progresso``: catálogo, banco e cliente do wger reais.

    Os testes trocam esta função por dublês da fronteira (wger e banco).
    """
    from coach.catalog import CatalogError, load_catalog
    from coach.db.session import build_engine, build_session_factory
    from coach.plans.store import SqlPlanStore
    from coach.settings import Settings
    from coach.wger import WgerClient

    settings = Settings()
    catalog_path = Path(catalog_arg) if catalog_arg else Path(settings.catalog_path)
    try:
        catalog = load_catalog(catalog_path)
    except (OSError, CatalogError) as error:
        _fail(f"não consegui carregar o catálogo: {error}")
    try:
        store = SqlPlanStore(build_session_factory(build_engine()))
    except ValueError as error:
        _fail(str(error))
    try:
        wger = WgerClient.from_settings()
    except ValueError as error:
        _fail(str(error))
    return wger, store, catalog


def _handle_duration_measure(args: argparse.Namespace) -> None:
    """``coach duracao medir``: imprime a duração real contra a estimada."""
    from coach.duration import measured_duration_text
    from coach.wger.errors import WgerError

    wger, store = _duration_dependencies()
    try:
        with wger:
            print(measured_duration_text(wger, store))
    except WgerError as error:
        _fail(f"o wger respondeu com erro: {error}")


def _duration_dependencies() -> tuple[WgerClient, SqlPlanStore]:
    """Fiação do ``coach duracao``: banco do Coach e cliente do wger reais.

    Os testes trocam esta função por dublês da fronteira (wger e banco).
    """
    from coach.db.session import build_engine, build_session_factory
    from coach.plans.store import SqlPlanStore
    from coach.wger import WgerClient

    try:
        store = SqlPlanStore(build_session_factory(build_engine()))
    except ValueError as error:
        _fail(str(error))
    try:
        wger = WgerClient.from_settings()
    except ValueError as error:
        _fail(str(error))
    return wger, store


def _parse_uuid(raw: str) -> UUID:
    try:
        return UUID(raw)
    except ValueError:
        _fail(f"«{raw}» não é um id de versão (UUID); veja «coach plano gerar»")


def _parse_date(raw: str) -> date:
    try:
        return date.fromisoformat(raw)
    except ValueError:
        _fail(f"«{raw}» não é uma data AAAA-MM-DD")


def _fail(message: str) -> NoReturn:
    print(message, file=sys.stderr)
    raise SystemExit(1)
