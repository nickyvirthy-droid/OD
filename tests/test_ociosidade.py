"""Estacionar sozinho após 24 h sem uso (ordem do dono, 30/11 → 02/12).

O dono perguntou se a ferramenta religada *"volta a desligar depois de um
tempo sem usar, 24 horas?"* e fechou o número em 24 h. Aqui ficam provadas
as peças de `tools/monitor/ociosidade.py`, sem docker e sem rede:

- o sinal de uso é o log das ferramentas, com as NOSSAS sondas filtradas
  (UA `OmegaDrakon-Health/1.0` e a linha crua do flatnotes);
- log ilegível **nunca** autoriza parar, e ferramenta parada só zera o
  relógio;
- container que subiu depois do último uso (religar/reboot) reinicia a
  contagem;
- o stop é `docker compose stop` com argv fixo e só para serviço conhecido;
- o aviso no Telegram é best-effort: falha de aviso não derruba o ciclo.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from tools.monitor import ociosidade as oc


AGORA = 1_800_000_000.0  # epoch fixo dos testes


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


class _DockerFalso:
    """Responde inspect/logs/compose de forma determinística e registra tudo."""

    def __init__(
        self,
        *,
        iniciado_em: float,
        status: str = "running",
        logs: str = "",
        logs_rc: int = 0,
        stop_rc: int = 0,
    ) -> None:
        self.iniciado_em = iniciado_em
        self.status = status
        self.logs = logs
        self.logs_rc = logs_rc
        self.stop_rc = stop_rc
        self.chamadas: list[list[str]] = []

    def __call__(self, argv, timeout_s):
        self.chamadas.append(list(argv))
        if argv[1] == "inspect" and "StartedAt" in " ".join(argv):
            return 0, _iso(self.iniciado_em) + "\n", ""
        if argv[1] == "inspect":
            return 0, self.status + "\n", ""
        if argv[1] == "logs":
            return self.logs_rc, self.logs, "falha ao ler o log"
        if argv[1] == "compose":
            return self.stop_rc, "", "" if self.stop_rc == 0 else "morto"
        raise AssertionError(f"comando inesperado: {argv}")

    def stops(self) -> list[str]:
        return [c[-1] for c in self.chamadas if c[1] == "compose"]


# ---------------------------------------------------------------------------
#  Sinal de uso
# ---------------------------------------------------------------------------

class TestLinhasDeUso:
    def test_sondas_do_od_nao_sao_uso(self) -> None:
        log = (
            '172.19.0.1 - - [02/Dec/2026:13:01:08] "GET / HTTP/1.1" 200 '
            '- "OmegaDrakon-Health/1.0"\n'
            '172.19.0.1 - - [02/Dec/2026:13:02:08] "GET / HTTP/1.1" 200 '
            '- "OmegaDrakon-Health/1.0"\n'
        )
        assert oc.linhas_de_uso(log) == 0

    def test_requisicao_de_gente_conta(self) -> None:
        log = (
            '10.0.0.5 - - [02/Dec/2026:13:03:00] "GET /tools HTTP/1.1" 200 '
            '- "Mozilla/5.0"\n'
            '172.19.0.1 - - [02/Dec/2026:13:02:08] "GET / HTTP/1.1" 200 '
            '- "OmegaDrakon-Health/1.0"\n'
        )
        assert oc.linhas_de_uso(log) == 1

    def test_sonda_sem_ua_do_flatnotes_tambem_e_filtrada(self) -> None:
        log = (
            '2026-12-02 13:02:08 [INFO]: 172.19.0.1:35506 - '
            '"GET / HTTP/1.1" 200\n'
            '2026-12-02 13:03:00 [INFO]: 10.0.0.5:4000 - '
            '"GET /api/notes HTTP/1.1" 200\n'
        )
        assert oc.linhas_de_uso(log) == 1

    def test_caderno_aberto_conta_como_uso_mesmo_sem_ua(self) -> None:
        # Dono, 02/12: o caderno entra na hibernação de 24 h. Abrir uma nota
        # é uso, e o flatnotes registra sem User-Agent — só o caminho muda.
        log = (
            '2026-12-02 14:10:00 [INFO]: 10.0.0.5:4000 - '
            '"GET /note/abc123 HTTP/1.1" 200\n'
            '2026-12-02 14:10:05 [INFO]: 10.0.0.5:4000 - '
            '"GET /api/notes/abc123 HTTP/1.1" 200\n'
        )
        assert oc.linhas_de_uso(log) == 2

    def test_log_vazio_ou_none_nao_conta(self) -> None:
        assert oc.linhas_de_uso("") == 0
        assert oc.linhas_de_uso(None) == 0  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
#  Configuração
# ---------------------------------------------------------------------------

class TestConfiguracao:
    def test_padrao_24_horas(self, monkeypatch) -> None:
        monkeypatch.delenv("OD_ESTACIONAR_HORAS", raising=False)
        assert oc.horas() == 24.0

    @pytest.mark.parametrize("valor", ["", "abc", "0", "-3"])
    def test_valor_invalido_cai_no_padrao(self, valor: str) -> None:
        assert oc.horas(valor) == 24.0

    def test_candidatos_do_env(self) -> None:
        assert oc.candidatos("it-tools, cyberchef") == ["it-tools", "cyberchef"]

    def test_padrao_inclui_o_caderno(self, monkeypatch) -> None:
        # Ordem do dono (02/12): caderno parado 24 h também estaciona.
        monkeypatch.delenv("OD_ESTACIONAR_AUTO", raising=False)
        assert "flatnotes" in oc.candidatos()

    def test_candidato_fora_do_catalogo_e_ignorado(self) -> None:
        assert oc.candidatos("it-tools, hacker-tool") == ["it-tools"]

    def test_servico_invalido_nao_toca_no_docker(self) -> None:
        class _Explode:
            def __call__(self, argv, timeout_s):
                raise AssertionError("não podia chamar o docker")

        assert oc.estacionar("../etc", _Explode())["ok"] is False


# ---------------------------------------------------------------------------
#  Decisão pura
# ---------------------------------------------------------------------------

class TestAvaliar:
    def test_ferramenta_parada_nao_estaciona_de_novo(self) -> None:
        decisao = oc.avaliar(
            "it-tools", "exited", "", agora=AGORA,
            anterior={"ultimo_uso": AGORA - 500_000},
        )
        assert decisao["acao"] == "nada"
        assert decisao["estado"]["ultimo_uso"] is None

    def test_primeira_vez_no_ar_comeca_a_contar_agora(self) -> None:
        decisao = oc.avaliar("it-tools", "running", "", agora=AGORA)
        assert decisao["acao"] == "base"
        assert decisao["estado"]["ultimo_uso"] == AGORA

    def test_uso_agora_atualiza_o_relogio(self) -> None:
        decisao = oc.avaliar(
            "it-tools", "running", "10.0.0.5 \"GET /x\" 200 Mozilla\n",
            agora=AGORA, anterior={"ultimo_uso": AGORA - 90_000},
        )
        assert decisao["acao"] == "uso"
        assert decisao["estado"]["ultimo_uso"] == AGORA

    def test_23_horas_ainda_nao_estaciona(self) -> None:
        decisao = oc.avaliar(
            "it-tools", "running", "", agora=AGORA,
            anterior={"ultimo_uso": AGORA - 23 * 3600},
        )
        assert decisao["acao"] == "ociosa"

    def test_24_horas_estaciona(self) -> None:
        decisao = oc.avaliar(
            "cyberchef", "running", "", agora=AGORA,
            anterior={"ultimo_uso": AGORA - 24 * 3600},
        )
        assert decisao["acao"] == "estacionar"

    def test_log_ilegivel_nunca_estaciona(self) -> None:
        decisao = oc.avaliar(
            "it-tools", "running", None, agora=AGORA,
            anterior={"ultimo_uso": AGORA - 48 * 3600},
        )
        assert decisao["acao"] == "ociosa"

    def test_sem_historico_nao_usa_start_antigo_como_ultimo_uso(self) -> None:
        # Regressão medida em 02/12: sem estado, o start de 37 h atrás virava
        # "último uso" e o ensaio estacionou as duas ferramentas sem ter lido
        # o log desse período.
        decisao = oc.avaliar(
            "it-tools", "running", "", agora=AGORA,
            iniciado_em=AGORA - 37 * 3600,
        )
        assert decisao["acao"] == "base"
        assert decisao["estado"]["ultimo_uso"] == AGORA

    def test_religar_reinicia_a_contagem(self) -> None:
        # Último uso há 2 dias, mas o container subiu há 5 min (religar).
        decisao = oc.avaliar(
            "it-tools", "running", "", agora=AGORA,
            anterior={"ultimo_uso": AGORA - 2 * 86400},
            iniciado_em=AGORA - 300,
        )
        assert decisao["acao"] == "ociosa"
        assert decisao["estado"]["ultimo_uso"] == AGORA - 300


# ---------------------------------------------------------------------------
#  Ciclo com docker falso
# ---------------------------------------------------------------------------

class TestCiclo:
    def _estado(self, tmp_path: Path, ultimo_uso: float) -> Path:
        caminho = tmp_path / "ociosidade.json"
        oc.gravar_estado({"it-tools": {"ultimo_uso": ultimo_uso}}, caminho)
        return caminho

    def test_ociosa_de_24h_e_estacionada_e_avisada(self, tmp_path) -> None:
        caminho = self._estado(tmp_path, AGORA - 25 * 3600)
        docker = _DockerFalso(iniciado_em=AGORA - 3 * 86400)
        avisos: list[str] = []

        laudo = oc.ciclo(
            runner=docker, agora=AGORA, caminho=caminho, limite_horas=24.0,
            nomes=["it-tools"], enviar=avisos.append,
        )

        assert docker.stops() == ["it-tools"]
        assert laudo["ferramentas"]["it-tools"]["acao"] == "estacionar"
        assert laudo["ferramentas"]["it-tools"]["estacionada"] is True
        assert any("it-tools" in texto and "24" in texto for texto in avisos)
        gravado = oc.ler_estado(caminho)["it-tools"]
        assert gravado["estacionado_em"]
        assert gravado["ultimo_uso"] is None

    def test_uso_recente_nao_estaciona(self, tmp_path) -> None:
        caminho = self._estado(tmp_path, AGORA - 3600)
        docker = _DockerFalso(
            iniciado_em=AGORA - 3600,
            logs='10.0.0.5 - - "GET / HTTP/1.1" 200 - "Mozilla/5.0"\n',
        )
        laudo = oc.ciclo(
            runner=docker, agora=AGORA, caminho=caminho, limite_horas=24.0,
            nomes=["it-tools"], enviar=lambda _t: None,
        )
        assert docker.stops() == []
        assert laudo["ferramentas"]["it-tools"]["acao"] == "uso"

    def test_log_ilegivel_nao_para_nada(self, tmp_path) -> None:
        caminho = self._estado(tmp_path, AGORA - 72 * 3600)
        docker = _DockerFalso(iniciado_em=AGORA - 72 * 3600, logs_rc=1)
        laudo = oc.ciclo(
            runner=docker, agora=AGORA, caminho=caminho, limite_horas=24.0,
            nomes=["it-tools"], enviar=lambda _t: None,
        )
        assert docker.stops() == []
        assert laudo["ferramentas"]["it-tools"]["acao"] == "ociosa"

    def test_container_parado_limpa_o_registro_sem_stop(self, tmp_path) -> None:
        caminho = self._estado(tmp_path, AGORA - 100 * 3600)
        docker = _DockerFalso(iniciado_em=AGORA - 100 * 3600, status="exited")
        laudo = oc.ciclo(
            runner=docker, agora=AGORA, caminho=caminho, limite_horas=24.0,
            nomes=["it-tools"], enviar=lambda _t: None,
        )
        assert docker.stops() == []
        assert laudo["ferramentas"]["it-tools"]["acao"] == "nada"
        assert "it-tools" not in oc.ler_estado(caminho)

    def test_falha_do_compose_nao_finge_estacionada(self, tmp_path) -> None:
        caminho = self._estado(tmp_path, AGORA - 30 * 3600)
        docker = _DockerFalso(iniciado_em=AGORA - 30 * 3600, stop_rc=1)
        laudo = oc.ciclo(
            runner=docker, agora=AGORA, caminho=caminho, limite_horas=24.0,
            nomes=["it-tools"], enviar=lambda _t: None,
        )
        assert laudo["ferramentas"]["it-tools"]["estacionada"] is False
        gravado = oc.ler_estado(caminho)["it-tools"]
        assert gravado["estacionado_em"] is None
        assert "morto" in (gravado["erro"] or "")

    def test_aviso_que_falha_nao_derruba_o_ciclo(self, tmp_path) -> None:
        caminho = self._estado(tmp_path, AGORA - 30 * 3600)
        docker = _DockerFalso(iniciado_em=AGORA - 30 * 3600)

        def telegram_fora(_texto: str) -> None:
            raise OSError("sem rede")

        laudo = oc.ciclo(
            runner=docker, agora=AGORA, caminho=caminho, limite_horas=24.0,
            nomes=["it-tools"], enviar=telegram_fora,
        )
        assert laudo["ferramentas"]["it-tools"]["estacionada"] is True

    def test_estado_corrompido_nao_impede_o_ciclo(self, tmp_path) -> None:
        caminho = tmp_path / "ociosidade.json"
        caminho.write_text("{nao é json", encoding="utf-8")
        docker = _DockerFalso(iniciado_em=AGORA - 100)
        # Estado corrompido = sem histórico; não pode estacionar por isso.
        docker.stop_rc = 0
        laudo = oc.ciclo(
            runner=docker, agora=AGORA, caminho=caminho, limite_horas=24.0,
            nomes=["it-tools"], enviar=lambda _t: None,
        )
        # Sem estado anterior o relógio começa AGORA (o passado não foi lido).
        assert laudo["ferramentas"]["it-tools"]["acao"] == "base"
        assert laudo["ferramentas"]["it-tools"]["ultimo_uso"] == AGORA
        assert docker.stops() == []

    def test_comando_do_stop_e_fixo_e_aponta_o_compose_do_repo(
        self, tmp_path
    ) -> None:
        caminho = self._estado(tmp_path, AGORA - 30 * 3600)
        docker = _DockerFalso(iniciado_em=AGORA - 30 * 3600)
        oc.ciclo(
            runner=docker, agora=AGORA, caminho=caminho, limite_horas=24.0,
            nomes=["it-tools"], enviar=lambda _t: None,
        )
        stop = next(c for c in docker.chamadas if c[1] == "compose")
        assert stop == ["docker", "compose", "-f", str(oc.COMPOSE_FILE),
                        "stop", "it-tools"]


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------

class TestCLI:
    def test_json_imprime_laudo(self, tmp_path, monkeypatch, capsys) -> None:
        monkeypatch.setattr(oc, "ESTADO_PADRAO", tmp_path / "estado.json")
        monkeypatch.setattr(oc, "candidatos", lambda _v=None: [])
        assert oc.main(["--json", "--sem-aviso"]) == 0
        laudo = json.loads(capsys.readouterr().out)
        assert laudo["limite_horas"] == 24.0
        assert laudo["ferramentas"] == {}
