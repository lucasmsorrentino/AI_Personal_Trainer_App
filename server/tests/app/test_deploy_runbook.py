"""Guardiões dos runbooks ``docs/DEPLOY.md`` e ``docs/BACKUP.md``.

Lacunas que o uso real achou:

- a primeira subida (T-029) exigiu: caminho sem ``rsync``, operador do
  ``tailscale`` e conferência de portas antes do ``up``;
- a stack em uso (T-066) exigiu: recarga do nginx depois de recriar o
  ``web`` (o IP velho cached dá 502), migração do ``.env`` anterior à
  variável ``X_FORWARDED_PROTO_HEADER_SET`` e custódia coerente da chave
  ``age`` no ``BACKUP.md`` (a chave mora no notebook, com cópia fora dele).
"""

from pathlib import Path

_RUNBOOK = Path(__file__).resolve().parents[2] / "docs" / "DEPLOY.md"
_BACKUP = Path(__file__).resolve().parents[2] / "docs" / "BACKUP.md"


def _primeiro_bloco_apos(texto: str, marcador: str) -> str:
    """Primeiro bloco de código cercado por ``` que vem depois de ``marcador``."""
    inicio = texto.index(marcador)
    abre = texto.index("```", inicio) + 3
    fecha = texto.index("```", abre)
    return texto[abre:fecha]


def test_runbook_leva_codigo_sem_exigir_rsync() -> None:
    """O caminho sem GitHub inclui ``git archive`` extraído com ``tar -x``."""
    texto = _RUNBOOK.read_text(encoding="utf-8")
    assert "git archive" in texto
    assert "tar -x" in texto


def test_runbook_publica_sem_sudo_apos_operator() -> None:
    """Definido o operador, o script de publicação roda sem ``sudo``."""
    texto = _RUNBOOK.read_text(encoding="utf-8")
    assert "set --operator" in texto
    assert "sudo sh deploy/tailscale-serve.sh" not in texto


def test_runbook_confere_portas_antes_do_primeiro_up() -> None:
    """O runbook manda conferir as portas em uso (``ss -tln``) antes do ``up``."""
    assert "ss -tln" in _RUNBOOK.read_text(encoding="utf-8")


def test_runbook_confere_tambem_a_porta_do_coach() -> None:
    """R1: a conferência de portas inclui o Coach (``COACH_HTTP_PORT``, 8083)."""
    texto = _RUNBOOK.read_text(encoding="utf-8")
    assert "COACH_HTTP_PORT" in texto
    assert "8083" in texto


def test_runbook_usa_dropin_para_a_tampa() -> None:
    """A tampa é desligada por drop-in do logind, não por ``sed`` no .conf.

    O drop-in em ``logind.conf.d`` vale por cima do ``logind.conf`` e sobrevive
    a atualizações do pacote; o ``systemd`` 255 não tem ``reload`` para o
    logind, então o passo termina com ``restart``.
    """
    texto = _RUNBOOK.read_text(encoding="utf-8")
    assert "logind.conf.d/10-no-lid-suspend.conf" in texto
    assert "systemctl restart systemd-logind" in texto
    assert "sed -i" not in texto
    assert "HandleLidSwitch=ignore" in texto


def test_runbook_diz_a_condicao_real_do_admin() -> None:
    """R3: o reset do admin só acontece em base vazia; troca de senha persiste.

    A imagem fixada ``docker.io/wger/server:2.7.0`` só roda
    ``create_or_reset_admin`` quando a base não tem nenhum usuário (ou pela
    tarefa explícita) — a troca de senha ou a desativação do ``admin``
    persiste entre restarts. A senha padrão não aparece escrita.
    """
    texto = _RUNBOOK.read_text(encoding="utf-8")
    assert "wger/server:2.7.0" in texto
    assert "persiste" in texto
    condicao_base_vazia = (
        "base vazia" in texto
        or "base sem usuários" in texto
        or "não tem nenhum usuário" in texto
    )
    assert condicao_base_vazia, "o runbook deve citar a condição de base vazia"
    assert "a cada start" not in texto
    assert "adminadmin" not in texto, "a senha padrão do admin não pode estar escrita"


def test_runbook_diz_que_o_serve_nao_sobrescreve_rota() -> None:
    """R2: o runbook documenta que rota de outro destino aborta a publicação."""
    texto = _RUNBOOK.read_text(encoding="utf-8")
    assert "outro destino" in texto
    assert "status --json" in texto


def test_runbook_da_ao_coach_o_acesso_ao_wger_depois_do_usuario() -> None:
    """T-079: o passo 5b vem depois de «Usuário do wger» e prepara o acesso do Coach.

    Sem as três variáveis no ``.env``, ``coach progresso mostrar`` e a
    aprovação do plano respondem «wger não configurado». O passo manda
    preencher as variáveis, recriar só o Coach e conferir a leitura.
    """
    texto = _RUNBOOK.read_text(encoding="utf-8")
    assert "## 5b" in texto, "o DEPLOY.md precisa do passo 5b depois de «Usuário do wger»"
    usuario = texto.index("## 5. Usuário do wger")
    passo = texto.index("## 5b")
    publicar = texto.index("## 6. Publicar")
    assert usuario < passo < publicar, "o passo 5b vem depois de «Usuário do wger»"
    secao = texto[passo:publicar]
    assert "COACH_WGER_URL" in secao
    assert "COACH_WGER_USER" in secao
    assert "COACH_WGER_PASSWORD" in secao
    assert "http://web:8000" in secao
    assert "docker compose up -d coach" in secao
    assert "coach progresso mostrar" in secao


def test_atualizacao_recarrega_nginx_depois_do_ultimo_up() -> None:
    """§7: a recarga do nginx vem depois do último ``up -d``, com o porquê.

    O nginx resolve o ``upstream wger`` só quando carrega a configuração:
    recriar o ``web`` sem recarregar deixa o nginx no IP velho e todas as
    rotas respondem 502 (aconteceu de verdade no notebook em 10/11/2026).
    """
    texto = _RUNBOOK.read_text(encoding="utf-8")
    bloco = _primeiro_bloco_apos(texto, "## 7. Atualizar a stack")
    recarga = bloco.find("docker compose exec nginx nginx -s reload")
    assert recarga != -1, "a §7 precisa de `docker compose exec nginx nginx -s reload`"
    ultimo_up = bloco.rfind("docker compose up -d")
    assert ultimo_up != -1, "a §7 não tem `docker compose up -d`"
    assert recarga > ultimo_up, (
        "a recarga do nginx tem de vir depois do último `up -d`: o nginx segue "
        "apontando para o IP velho do contêiner recriado"
    )
    secao = texto[texto.index("## 7. Atualizar a stack") : texto.index("## 8.")]
    assert "guarda o IP do contêiner recriado" in secao, (
        "a §7 tem de explicar em uma frase por que a recarga é necessária"
    )


def test_migracao_de_stack_com_env_antigo_confere_https_no_next() -> None:
    """Migração do ``.env`` anterior à variável: linha à mão, ``up``, recarga, ``curl``.

    Quem já tem um ``.env`` gerado antes do ticket não regenera o arquivo (as
    senhas mudariam junto): acrescenta a linha à mão, recria o ``web``,
    recarrega o nginx e confere no ``curl`` que o ``next`` da paginação sai
    com https://.
    """
    texto = _RUNBOOK.read_text(encoding="utf-8")
    marcador = "### Migração"
    assert marcador in texto, (
        "o DEPLOY.md precisa da migração para quem já tem um .env do ticket anterior"
    )
    trecho = texto[texto.index(marcador) :]
    bloco = _primeiro_bloco_apos(trecho, marcador)
    up_web = bloco.find("docker compose up -d web")
    recarga = bloco.find("docker compose exec nginx nginx -s reload")
    assert up_web != -1, "a migração precisa de `docker compose up -d web`"
    assert recarga != -1 and recarga > up_web, (
        "a migração precisa recarregar o nginx depois de recriar o `web`"
    )
    assert "à mão" in trecho and "sem regenerar" in trecho, (
        "a migração manda acrescentar a linha à mão, sem regenerar o .env"
    )
    assert "curl" in bloco, "a migração precisa da conferência com curl"
    assert '"next"' in bloco and "https://" in bloco, (
        "a conferência do curl deve mostrar o `next` da paginação com https://"
    )


def test_backup_custodia_da_chave_age_coerente_com_o_padrao() -> None:
    """BACKUP.md §3: a chave mora no notebook com 644 e uma cópia fica fora dele.

    Decisão do Lucas (09/11/2026): a chave fica no notebook para o teste
    mensal rodar sozinho. O «apague depois do teste», o «644 só durante o
    teste» e a menção ao «arquiteto» são texto de processo e saem da doc de
    produto.
    """
    # texto corrido: a frase guarda contra conteúdo, não contra quebra de linha
    texto = " ".join(_BACKUP.read_text(encoding="utf-8").split())
    assert "apague depois do teste" not in texto
    assert "só durante o teste" not in texto
    assert "quem a remove é o arquiteto" not in texto
    assert "backup/keys/age.key" in texto, "o §3 cita o caminho da chave no notebook"
    assert "chmod 644 backup/keys/age.key" in texto, "a chave fica com 644 para o uid 100"
    assert "uid 100" in texto, "o §3 diz por que 644: o contêiner roda como uid 100"
    assert "protegida pelo `~` do dono" in texto, "o §3 explica que a pasta é protegida"
    assert "fora do notebook" in texto, "uma cópia da chave tem de existir fora do notebook"
    assert "ilegíveis se o notebook morrer" in texto, "o §3 diz o risco de faltar a cópia"
    assert "restore_test.sh" in texto, "o teste manual (fora de hora) continua documentado"
