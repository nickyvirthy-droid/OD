"""OMEGA DRAKON • TESTS
Módulo: tests/test_offsite_quinzenal.py
Descrição: Testes do backup quinzenal para o canal do Telegram
           (core/offsite_quinzenal.py, ordem do dono 04/12/2026): 1
           completa + 3 complementares a cada 8 semanas — decisão pura,
           diff por inode entre snapshots, montagem/restauração dos
           tars (raiz fixa `od_snapshot/`), envio retomável com retry
           de flood, falha com push (cooldown 6 h), check não-crítico
           no /health e fiação do launcher.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - core/offsite_quinzenal.py
  - tests/test_offsite.py (padrão da casa: push falso, env por dict,
    urlopen falso)
"""

from __future__ import annotations

import json
import os
import tarfile
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import pytest

from core.offsite_quinzenal import (
    COMPLEMENTAR,
    COMPLETA,
    RAIZ_TAR,
    QuinzenalConfig,
    QuinzenalService,
    avaliar_quinzenal,
    build_service,
    diferenca,
    enviar_parte,
    montar_completa,
    montar_complementar,
    varrer_arvore,
)
from observability.health import HealthMonitor

# Relógio fixo do bootstrap: 05/12/2026 06:00 (depois da janela 05:00).
AGORA = datetime(2026, 12, 5, 6, 0).timestamp()
DOIS_SEMANAS = 14 * 86400.0


# ---------------------------------------------------------------------------
# Dublês (padrão da casa)
# ---------------------------------------------------------------------------

class _Push:
    """PushService de mentira: só registra o que teria ido ao celular."""

    def __init__(self, levantar: bool = False) -> None:
        self.envios: list[tuple[str, str]] = []
        self.levantar = levantar

    def notify(self, titulo: str, corpo: str, data: dict | None = None) -> None:
        if self.levantar:
            raise RuntimeError("FCM fora")
        self.envios.append((titulo, corpo))


class _Resposta:
    """Resposta fake do urlopen (o corpo é o JSON do Bot API)."""

    def __init__(self, carga: dict) -> None:
        self._corpo = json.dumps(carga).encode("utf-8")

    def read(self) -> bytes:
        return self._corpo

    def __enter__(self) -> "_Resposta":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class _Telegram:
    """Telegram de mentira: registra cada envio e devolve ok."""

    def __init__(self) -> None:
        self.envios: list[dict] = []

    def urlopen(self, req: urllib.request.Request, timeout: float = 0.0):
        self.envios.append({"url": req.full_url, "corpo": req.data})
        return _Resposta({"ok": True})


class _Relogio:
    """Relógio de parede mutável (a agenda é hora do dono)."""

    def __init__(self, valor: float) -> None:
        self.valor = valor

    def __call__(self) -> float:
        return self.valor


def _env(dados: dict[str, str]):
    return lambda nome, padrao: dados.get(nome, padrao)


def _snapshot(raiz: Path, nome: str, arquivos: dict[str, str], *,
              links: dict[str, str] | None = None,
              herda: dict[str, str] | None = None) -> Path:
    """Cria um snapshot-dir: arquivos novos, symlinks e hardlinks.

    `herda` liga (hardlink) caminho→caminho de OUTRO snapshot: é o que
    o `rsync --link-dest` faz com o arquivo inalterado, e é a base de
    toda a comparação por inode.
    """
    destino = raiz / nome
    destino.mkdir(parents=True, exist_ok=True)
    for rel, texto in arquivos.items():
        alvo = destino / rel
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(texto)
    for rel, origem in (links or {}).items():
        alvo = destino / rel
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.symlink_to(origem)
    for rel, origem in (herda or {}).items():
        alvo = destino / rel
        alvo.parent.mkdir(parents=True, exist_ok=True)
        os.link(origem, alvo)
    return destino


@pytest.fixture()
def snapshots(tmp_path: Path) -> tuple[Path, Path]:
    """Raiz + par (base, atual) para diff/montagem: 21/11 → 05/12."""
    raiz = tmp_path / "od_snapshots"
    base = _snapshot(raiz, "snapshot_od-2026-11-21_0340", {
        "home/alex/velho.txt": "some depois",
        "home/alex/muda.txt": "versao 1",
        "home/alex/fixo.txt": "igual sempre",
    }, links={"link": "home/alex/fixo.txt"})
    atual = _snapshot(raiz, "snapshot_od-2026-12-05_0353", {
        "home/alex/muda.txt": "versao 2 bem mais longa",
        "home/alex/novo.txt": "criado depois",
    }, links={"link": "home/alex/muda.txt"},
        herda={"home/alex/fixo.txt": str(base / "home/alex/fixo.txt")})
    return base, atual


def _svc(tmp_path: Path, snapshots_dir: Path, *, push=None, aviso=None,
         fatia: int = 2048, relogio: _Relogio | None = None,
         **cfg_extra) -> QuinzenalService:
    cfg = QuinzenalConfig(
        token="123:abc", chat_id="-1001234567890",
        snapshots=snapshots_dir,
        staging=tmp_path / "od_quinzenal",
        estado_path=tmp_path / "data" / "offsite_quinzenal_state.json",
        fatia_max=fatia, versao="9.9.9", **cfg_extra,
    )
    return QuinzenalService(
        cfg=cfg, push=push, aviso=aviso,
        clock=relogio or _Relogio(AGORA), dormir=lambda _s: None,
    )


# ---------------------------------------------------------------------------
# Decisão (pura)
# ---------------------------------------------------------------------------

class TestDecisao:
    def test_bootstrap_sem_estado_e_completa(self) -> None:
        d = avaliar_quinzenal({}, agora_wall=AGORA, hora="05:00")
        assert (d.acao, d.tipo) == ("rodar", COMPLETA)

    def test_antes_da_hora_aguarda(self) -> None:
        antes = datetime(2026, 12, 5, 4, 0).timestamp()
        d = avaliar_quinzenal({}, agora_wall=antes, hora="05:00")
        assert (d.acao, d.motivo) == ("aguardar", "antes_da_hora")

    def test_quinzena_cumprida_aguarda_ja_feito(self) -> None:
        estado = {"ultimo": {"enviado_em": AGORA}}
        d = avaliar_quinzenal(estado, agora_wall=AGORA, hora="05:00")
        assert (d.acao, d.motivo) == ("aguardar", "ja_feito")

    def test_depois_de_quatorze_dias_roda(self) -> None:
        estado = {"ultimo": {"enviado_em": AGORA}, "ciclo": 1}
        d = avaliar_quinzenal(estado, agora_wall=AGORA + DOIS_SEMANAS,
                              hora="05:00")
        assert (d.acao, d.tipo) == ("rodar", COMPLEMENTAR)

    @pytest.mark.parametrize(
        "ciclo,esperado",
        [(0, COMPLETA), (1, COMPLEMENTAR), (2, COMPLEMENTAR),
         (3, COMPLEMENTAR), (4, COMPLETA), (5, COMPLETA)],
    )
    def test_ciclo_um_completa_tres_complementares(
            self, ciclo: int, esperado: str) -> None:
        """1 completa + 3 complementares = ciclo de 8 semanas."""
        estado = {"ultimo": {"enviado_em": AGORA}, "ciclo": ciclo}
        d = avaliar_quinzenal(estado, agora_wall=AGORA + DOIS_SEMANAS,
                              ciclo_max=4, hora="05:00")
        assert d.tipo == esperado

    def test_cadencia_configuravel(self) -> None:
        estado = {"ultimo": {"enviado_em": AGORA}, "ciclo": 1}
        d = avaliar_quinzenal(estado, agora_wall=AGORA + 7 * 86400.0,
                              cadencia_dias=7, hora="05:00")
        assert d.acao == "rodar"


# ---------------------------------------------------------------------------
# Varredura + diff por inode
# ---------------------------------------------------------------------------

class TestVarreduraEDiff:
    def test_diff_detecta_novos_mudados_e_deletados(
            self, snapshots: tuple[Path, Path]) -> None:
        base, atual = snapshots
        mudados, deletados = diferenca(varrer_arvore(atual),
                                       varrer_arvore(base))
        assert mudados == [
            "home/alex/muda.txt", "home/alex/novo.txt", "link",
        ]
        assert deletados == ["home/alex/velho.txt"]

    def test_hardlink_inalterado_nao_entra_no_diff(
            self, snapshots: tuple[Path, Path]) -> None:
        """Mesmo inode ⇒ não mudou: é o coração do complementar."""
        base, atual = snapshots
        antes = varrer_arvore(base)["home/alex/fixo.txt"]
        agora = varrer_arvore(atual)["home/alex/fixo.txt"]
        assert antes[0] == agora[0] != 0        # hardlink de verdade
        mudados, _ = diferenca(varrer_arvore(atual), varrer_arvore(base))
        assert "home/alex/fixo.txt" not in mudados

    def test_symlink_nao_e_percorrido(
            self, snapshots: tuple[Path, Path]) -> None:
        """Link p/ diretório não vaza alvo para dentro da comparação."""
        raiz = snapshots[0].parent
        _snapshot(raiz, "snapshot_od-2026-12-12_0340", {}, links={
            "link_dir": "home/alex",
        })
        arv = varrer_arvore(raiz / "snapshot_od-2026-12-12_0340")
        assert list(arv) == ["link_dir"]        # só o link, não a árvore
        assert arv["link_dir"][0] == "link"     # é o alvo, não um inode

    def test_symlink_mudado_e_detectado(
            self, snapshots: tuple[Path, Path]) -> None:
        """Alvo novo ⇒ o link muda (comparar mtime aqui seria mudo)."""
        base, atual = snapshots
        assert varrer_arvore(base)["link"] != varrer_arvore(atual)["link"]

    def test_symlink_com_mesmo_comprimento_e_mtime_troca_de_alvo(
            self, tmp_path: Path) -> None:
        """Regressão: o mtime do link é igual neste FS (medido 04/12).

        Dois alvos com o MESMO tamanho e o MESMO mtime só se separam
        pelo próprio alvo — foi o bug que o diff por (size, mtime)
        deixaria passar.
        """
        raiz = tmp_path / "od_snapshots"
        um = _snapshot(raiz, "snapshot_od-2026-11-21_0340", {},
                       links={"link": "aaaaaaaaaaaaaaaaaa"})
        dois = _snapshot(raiz, "snapshot_od-2026-12-05_0353", {},
                         links={"link": "bbbbbbbbbbbbbbbbbb"})
        v1, v2 = varrer_arvore(um)["link"], varrer_arvore(dois)["link"]
        assert v1[0] == v2[0] == "link"
        mudados, _ = diferenca(varrer_arvore(dois), varrer_arvore(um))
        assert mudados == ["link"]

    def test_varredura_de_diretorio_inexistente_e_vazio(
            self, tmp_path: Path) -> None:
        assert varrer_arvore(tmp_path / "nao-existe") == {}


# ---------------------------------------------------------------------------
# Montagem + restauração
# ---------------------------------------------------------------------------

class TestMontagem:
    def test_completa_tem_a_raiz_fixa_e_o_info(
            self, snapshots: tuple[Path, Path], tmp_path: Path) -> None:
        base, _ = snapshots
        destino = tmp_path / "full.tar.gz"
        montar_completa(base, destino, versao="1.2.3")
        with tarfile.open(destino) as tar:
            nomes = tar.getnames()
            info = json.loads(tar.extractfile("info_quinzenal.json").read())
        assert any(n == f"{RAIZ_TAR}/home/alex/muda.txt" for n in nomes)
        assert info["tipo"] == COMPLETA
        assert info["raiz"] == RAIZ_TAR
        assert info["od_version"] == "1.2.3"

    def test_complementar_so_leva_o_que_mudou(
            self, snapshots: tuple[Path, Path], tmp_path: Path) -> None:
        base, atual = snapshots
        destino = tmp_path / "comp.tar.gz"
        mudados, deletados = diferenca(varrer_arvore(atual),
                                       varrer_arvore(base))
        montar_complementar(atual, destino, base=base.name,
                            mudados=mudados, deletados=deletados)
        with tarfile.open(destino) as tar:
            nomes = set(tar.getnames())
            deletado = tar.extractfile("deletados.txt").read().decode()
        assert f"{RAIZ_TAR}/home/alex/novo.txt" in nomes
        assert f"{RAIZ_TAR}/home/alex/fixo.txt" not in nomes  # hardlink
        # O que sumiu vai só no recibo, não no tar.
        assert "home/alex/velho.txt" in deletado
        assert "home/alex/velho.txt" not in nomes

    def test_complementar_traz_info_com_a_base(
            self, snapshots: tuple[Path, Path], tmp_path: Path) -> None:
        base, atual = snapshots
        destino = tmp_path / "comp.tar.gz"
        mudados, deletados = diferenca(varrer_arvore(atual),
                                       varrer_arvore(base))
        montar_complementar(atual, destino, base=base.name,
                            mudados=mudados, deletados=deletados,
                            versao="1.2.3")
        with tarfile.open(destino) as tar:
            info = json.loads(tar.extractfile("info_quinzenal.json").read())
        assert info["tipo"] == COMPLEMENTAR
        assert info["base"] == base.name
        assert info["arquivos_mudados"] == len(mudados)
        assert info["deletados"] == len(deletados)
        assert "POR ORDEM" in info["restauracao"]

    def test_complementar_guarda_symlink_como_link(
            self, snapshots: tuple[Path, Path], tmp_path: Path) -> None:
        """O link sai como link — abrir seguiria o alvo (ou quebraria)."""
        base, atual = snapshots
        destino = tmp_path / "comp.tar.gz"
        montar_complementar(atual, destino, base=base.name,
                            mudados=["link"], deletados=[])
        with tarfile.open(destino) as tar:
            membro = tar.getmember(f"{RAIZ_TAR}/link")
        assert membro.issym()
        assert membro.linkname == "home/alex/muda.txt"

    def test_restauracao_em_ordem_monta_o_estado_final(
            self, snapshots: tuple[Path, Path], tmp_path: Path) -> None:
        """Complementar por cima da completa + deletados.txt aplicado."""
        base, atual = snapshots
        full = tmp_path / "full.tar.gz"
        comp = tmp_path / "comp.tar.gz"
        montar_completa(base, full)
        mudados, deletados = diferenca(varrer_arvore(atual),
                                       varrer_arvore(base))
        montar_complementar(atual, comp, base=base.name,
                            mudados=mudados, deletados=deletados)

        saida = tmp_path / "restauracao"
        with tarfile.open(full) as tar:
            tar.extractall(saida, filter="fully_trusted")
        assert (saida / f"{RAIZ_TAR}/home/alex/muda.txt").read_text() \
            == "versao 1"

        with tarfile.open(comp) as tar:
            tar.extractall(saida, filter="fully_trusted")
        raiz = saida / RAIZ_TAR
        assert (raiz / "home/alex/muda.txt").read_text() \
            == "versao 2 bem mais longa"
        assert (raiz / "home/alex/novo.txt").read_text() == "criado depois"
        # O deletado só sai quando o dono aplica o recibo.
        assert (raiz / "home/alex/velho.txt").exists()
        for linha in (saida / "deletados.txt").read_text().splitlines():
            if linha and not linha.startswith("#"):
                (raiz / linha).unlink()
        assert not (raiz / "home/alex/velho.txt").exists()


# ---------------------------------------------------------------------------
# Envio: retry de flood + recusa honesta
# ---------------------------------------------------------------------------

class TestEnviarParte:
    @staticmethod
    def _http(code: int, corpo: bytes) -> urllib.error.HTTPError:
        import io

        return urllib.error.HTTPError(
            "https://api.telegram.org", code, "erro",
            {}, io.BytesIO(corpo),
        )

    def test_429_com_retry_after_dorme_e_re_tenta(
            self, monkeypatch) -> None:
        chamadas = {"n": 0}

        def _urlopen(req, timeout=0.0):
            chamadas["n"] += 1
            if chamadas["n"] == 1:
                raise self._http(429, json.dumps(
                    {"parameters": {"retry_after": 7}}).encode())
            return _Resposta({"ok": True})

        dormidos: list[float] = []
        monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
        enviar_parte("t", "-1001", "a.tar.gz", b"gz", "legenda",
                     dormir=dormidos.append)
        assert chamadas["n"] == 2
        assert dormidos == [7.0]

    def test_429_na_ultima_tentativa_levanta(self, monkeypatch) -> None:
        def _urlopen(req, timeout=0.0):
            raise self._http(429, b"{}")

        monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
        with pytest.raises(urllib.error.HTTPError):
            enviar_parte("t", "-1001", "a.tar.gz", b"gz", "legenda",
                         tentativas=2, dormir=lambda _s: None)

    def test_5xx_re_tenta_com_backoff(self, monkeypatch) -> None:
        chamadas = {"n": 0}

        def _urlopen(req, timeout=0.0):
            chamadas["n"] += 1
            if chamadas["n"] < 3:
                raise self._http(503, b"{}")
            return _Resposta({"ok": True})

        dormidos: list[float] = []
        monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
        enviar_parte("t", "-1001", "a.tar.gz", b"gz", "legenda",
                     dormir=dormidos.append)
        assert chamadas["n"] == 3
        assert dormidos == [5.0, 10.0]

    def test_recusa_do_telegram_nao_re_tenta(self, monkeypatch) -> None:
        """`ok: false` (arquivo grande demais) é erro, não espera."""
        chamadas = {"n": 0}

        def _urlopen(req, timeout=0.0):
            chamadas["n"] += 1
            return _Resposta({"ok": False, "description": "TOO_BIG"})

        monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
        with pytest.raises(OSError, match="TOO_BIG"):
            enviar_parte("t", "-1001", "a.tar.gz", b"gz", "legenda",
                         dormir=lambda _s: None)
        assert chamadas["n"] == 1

    def test_queda_de_rede_re_tenta(self, monkeypatch) -> None:
        chamadas = {"n": 0}

        def _urlopen(req, timeout=0.0):
            chamadas["n"] += 1
            if chamadas["n"] == 1:
                raise urllib.error.URLError("sem rede")
            return _Resposta({"ok": True})

        monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
        enviar_parte("t", "-1001", "a.tar.gz", b"gz", "legenda",
                     dormir=lambda _s: None)
        assert chamadas["n"] == 2


# ---------------------------------------------------------------------------
# Ciclo do serviço
# ---------------------------------------------------------------------------

class TestTick:
    @staticmethod
    def _avisador():
        mensagens: list[str] = []
        return mensagens, lambda texto: mensagens.append(texto) or True

    def test_bootstrap_monta_completa_envia_e_grava_estado(
            self, tmp_path: Path, snapshots: tuple[Path, Path],
            monkeypatch) -> None:
        base, atual = snapshots
        tg = _Telegram()
        mensagens, aviso = self._avisador()
        monkeypatch.setattr(urllib.request, "urlopen", tg.urlopen)
        svc = _svc(tmp_path, atual.parent, aviso=aviso)

        res = svc.tick()

        assert len(res["enviados"]) == 1
        assert COMPLETA in res["enviados"][0]
        assert tg.envios, "a completa teve que subir para o canal"
        estado = json.loads(svc.cfg.estado_path.read_text())
        assert estado["ciclo"] == 1
        assert estado["base"]["snapshot"] == atual.name
        assert estado["ultimo"]["tipo"] == COMPLETA
        assert not list(svc.cfg.staging.glob("od-*.tar.gz"))  # tar apagado
        assert mensagens and mensagens[0].startswith("✅")

    def test_segundo_tick_na_mesma_janela_aguarda(
            self, tmp_path: Path, snapshots: tuple[Path, Path],
            monkeypatch) -> None:
        _, atual = snapshots
        monkeypatch.setattr(urllib.request, "urlopen", _Telegram().urlopen)
        svc = _svc(tmp_path, atual.parent, aviso=lambda _t: True)
        svc.tick()
        assert svc.tick() == {"aguardado": "ja_feito"}

    def test_complementar_depois_de_quatorze_dias(
            self, tmp_path: Path, snapshots: tuple[Path, Path],
            monkeypatch) -> None:
        """A corrente: completa (base) → complementar 2 semanas depois."""
        base, atual = snapshots
        raiz = atual.parent
        tg = _Telegram()
        monkeypatch.setattr(urllib.request, "urlopen", tg.urlopen)
        relogio = _Relogio(AGORA)
        mensagens, aviso = self._avisador()
        svc = _svc(tmp_path, raiz, aviso=aviso, relogio=relogio)
        svc.tick()                                   # completa (base)

        # Duas semanas depois: snapshot novo em cima da mesma árvore.
        depois = _snapshot(raiz, "snapshot_od-2026-12-19_0353", {
            "home/alex/muda.txt": "versao 3",
            "home/alex/depois.txt": "criado na semana 2",
        }, herda={"home/alex/fixo.txt": str(base / "home/alex/fixo.txt")})
        relogio.valor = AGORA + DOIS_SEMANAS
        res = svc.tick()

        assert len(res["enviados"]) == 1
        assert COMPLEMENTAR in res["enviados"][0]
        estado = json.loads(svc.cfg.estado_path.read_text())
        assert estado["ciclo"] == 2
        assert estado["base"]["snapshot"] == depois.name
        # O tar do complementar foi apagado e o resumo saiu no Telegram.
        assert not list(svc.cfg.staging.glob("od-*.tar.gz"))
        assert len(mensagens) == 2 and mensagens[1].startswith("✅")

    def test_sem_base_cai_para_completa(
            self, tmp_path: Path, snapshots: tuple[Path, Path],
            monkeypatch) -> None:
        """Base da corrente sumiu (retenção/manual) ⇒ refaz tudo."""
        _, atual = snapshots
        raiz = atual.parent
        monkeypatch.setattr(urllib.request, "urlopen", _Telegram().urlopen)
        relogio = _Relogio(AGORA)
        svc = _svc(tmp_path, raiz, aviso=lambda _t: True, relogio=relogio)
        svc.tick()                                   # completa: base = atual

        _snapshot(raiz, "snapshot_od-2026-12-19_0353",
                  {"home/alex/x.txt": "novo"})
        import shutil
        shutil.rmtree(atual)                         # base da corrente fora

        relogio.valor = AGORA + DOIS_SEMANAS
        svc.tick()

        estado = json.loads(svc.cfg.estado_path.read_text())
        assert estado["ultimo"]["tipo"] == COMPLETA
        assert estado["ciclo"] == 1

    def test_retoma_de_onde_parou(
            self, tmp_path: Path, snapshots: tuple[Path, Path],
            monkeypatch) -> None:
        """215 partes atravessam restart: progresso por parte no estado."""
        _, atual = snapshots
        tg = _Telegram()
        monkeypatch.setattr(urllib.request, "urlopen", tg.urlopen)
        svc = _svc(tmp_path, atual.parent, fatia=64,
                   aviso=lambda _t: True)
        # Primeira parte sobe, a segunda derruba o envio.
        origem = enviar_parte
        chamadas = {"n": 0}

        def _falha_na_segunda(token, chat, nome, dados, legenda, **kw):
            chamadas["n"] += 1
            if chamadas["n"] == 2:
                raise OSError("queda no meio do upload")
            return origem(token, chat, nome, dados, legenda, **kw)

        monkeypatch.setattr("core.offsite_quinzenal.enviar_parte",
                            _falha_na_segunda)
        push = _Push()
        svc = _svc(tmp_path, atual.parent, fatia=64, push=push,
                   aviso=lambda _t: True)

        primeira = svc.tick()
        assert primeira.get("erros")
        assert push.envios, "falha longa tem que gritar no celular"
        estado = json.loads(svc.cfg.estado_path.read_text())
        assert estado["progresso"]["partes_feitas"] == 1
        assert list(svc.cfg.staging.glob("od-*.tar.gz")), \
            "o tar fica até terminar de subir"

        # Segundo tick (restart): só as partes de baixo sobem.
        monkeypatch.setattr("core.offsite_quinzenal.enviar_parte", origem)
        enviadas_antes = len(tg.envios)
        segunda = svc.tick()
        assert len(segunda["enviados"]) == 1
        assert len(tg.envios) > enviadas_antes
        assert not list(svc.cfg.staging.glob("od-*.tar.gz"))
        assert len(push.envios) == 1, "o sucesso não manda novo alerta"

    def test_falha_repetida_grita_uma_vez_por_seis_horas(
            self, tmp_path: Path, snapshots: tuple[Path, Path],
            monkeypatch) -> None:
        _, atual = snapshots
        monkeypatch.setattr(urllib.request, "urlopen", _Telegram().urlopen)
        monkeypatch.setattr(
            "core.offsite_quinzenal.enviar_parte",
            lambda *a, **k: (_ for _ in ()).throw(OSError("sem canal")),
        )
        push = _Push()
        svc = _svc(tmp_path, atual.parent, push=push, aviso=lambda _t: True)

        svc.tick()
        svc.tick()

        assert len(push.envios) == 1

    def test_tar_orfao_e_enviado_mesmo_com_estado_perdido(
            self, tmp_path: Path, snapshots: tuple[Path, Path],
            monkeypatch) -> None:
        """Estado sumiu com o tar pronto: ele sobe mesmo assim."""
        _, atual = snapshots
        tg = _Telegram()
        monkeypatch.setattr(urllib.request, "urlopen", tg.urlopen)
        svc = _svc(tmp_path, atual.parent, aviso=lambda _t: True)
        svc.tick()                                   # completa monta+envia
        # Reinsere o tar "órfão" apagado e zera o estado.
        tar = next(svc.cfg.staging.glob("od-*.tar.gz"), None)
        assert tar is None, "o fluxo normal apaga o tar"
        svc._gravar_estado({})                       # estado perdido

        # Simula artefato deixado para trás por um crash no envio.
        svc.cfg.staging.mkdir(parents=True, exist_ok=True)
        antigo = svc.cfg.staging / "od-complementar-2026-12-01_0500.tar.gz"
        montar_completa(atual, antigo)
        res = svc.tick()

        assert len(res["enviados"]) == 1
        assert not antigo.exists()

    def test_build_falhando_grita_e_nao_deixa_tar(
            self, tmp_path: Path, snapshots: tuple[Path, Path],
            monkeypatch) -> None:
        _, atual = snapshots
        push = _Push()
        svc = _svc(tmp_path, atual.parent, push=push, aviso=lambda _t: True)
        monkeypatch.setattr(
            "core.offsite_quinzenal.montar_completa",
            lambda *a, **k: (_ for _ in ()).throw(OSError("HD caiu")),
        )

        res = svc.tick()

        assert res["erros"] and "montagem" in res["erros"][0]
        assert push.envios
        assert not list(svc.cfg.staging.glob("od-*.tar.gz"))
        assert not svc.cfg.estado_path.exists() or "progresso" not in \
            json.loads(svc.cfg.estado_path.read_text())

    def test_aguarda_quando_nao_ha_snapshot(
            self, tmp_path: Path) -> None:
        raiz = tmp_path / "od_snapshots"
        raiz.mkdir()
        svc = _svc(tmp_path, raiz, aviso=lambda _t: True)
        assert svc.tick() == {"aguardado": "sem_snapshot"}

    def test_aguarda_quando_a_hd_esta_fora(self, tmp_path: Path) -> None:
        svc = _svc(tmp_path, tmp_path / "nao-montado",
                   aviso=lambda _t: True)
        assert svc.tick() == {"aguardado": "sem_snapshot"}


# ---------------------------------------------------------------------------
# Saúde no /health
# ---------------------------------------------------------------------------

class TestSaude:
    def test_nunca_enviado_degrada(self, tmp_path: Path,
                                   snapshots: tuple[Path, Path]) -> None:
        _, atual = snapshots
        svc = _svc(tmp_path, atual.parent)
        saude = svc.check_saude()
        assert saude["ok"] is False
        assert "PENDENTE" in saude["detail"]

    def test_no_prazo_up(self, tmp_path: Path,
                         snapshots: tuple[Path, Path]) -> None:
        _, atual = snapshots
        svc = _svc(tmp_path, atual.parent)
        svc._gravar_estado({"ultimo": {"enviado_em": AGORA - 3 * 86400.0,
                                       "arquivo": "od-completa-x.tar.gz",
                                       "tipo": COMPLETA}})
        saude = svc.check_saude()
        assert saude["ok"] is True
        assert "od-completa-x.tar.gz" in saude["detail"]

    def test_vencido_degrada(self, tmp_path: Path,
                             snapshots: tuple[Path, Path]) -> None:
        _, atual = snapshots
        svc = _svc(tmp_path, atual.parent, cadencia_dias=14)
        svc._gravar_estado({"ultimo": {"enviado_em": AGORA - 30 * 86400.0,
                                       "arquivo": "antigo.tar.gz"}})
        saude = svc.check_saude()
        assert saude["ok"] is False
        assert "30.0 d" in saude["detail"]

    def test_registra_no_health(self, tmp_path: Path,
                                snapshots: tuple[Path, Path]) -> None:
        _, atual = snapshots
        svc = _svc(tmp_path, atual.parent)
        mon = HealthMonitor()
        assert svc.registrar_no_health(mon) == "quinzenal"
        assert svc.registrar_no_health(None) is None


# ---------------------------------------------------------------------------
# Build (env) + fiação do launcher
# ---------------------------------------------------------------------------

class TestBuildService:
    def test_desligado_por_env(self) -> None:
        assert build_service(_env({"OD_QUINZENAL": "0"})) is None

    def test_fora_sem_chat(self) -> None:
        assert build_service(_env({"OD_OFFSITE_TOKEN": "T"})) is None

    def test_fora_sem_token(self) -> None:
        assert build_service(_env({"OD_OFFSITE_CHAT": "-1001"})) is None

    def test_constrói_com_os_mesmos_snapshots_do_diario(
            self, tmp_path: Path) -> None:
        svc = build_service(_env({
            "OD_OFFSITE_CHAT": "-1001", "OD_OFFSITE_TOKEN": "T",
            "OD_HD_ALVOS": f"Mídias={tmp_path}",
            "OD_REPO_ROOT": str(tmp_path / "repo"),
        }))
        assert svc is not None
        # Uma fonte só de verdade: o mesmo alvo do snapshot diário.
        assert svc.cfg.snapshots == tmp_path / "od_snapshots"
        assert svc.cfg.staging == tmp_path / "od_quinzenal"
        assert svc.cfg.estado_path.name == "offsite_quinzenal_state.json"
        assert svc.cfg.ciclo_max == 4          # 1 completa + 3 complementares
        assert svc.cfg.cadencia_dias == 14
        assert svc.cfg.hora == "05:00"         # depois do verificador (04:45)

    def test_overrides_do_env(self, tmp_path: Path) -> None:
        svc = build_service(_env({
            "OD_OFFSITE_CHAT": "-1001", "OD_OFFSITE_TOKEN": "T",
            "OD_HD_ALVOS": f"Mídias={tmp_path}",
            "OD_REPO_ROOT": str(tmp_path / "repo"),
            "OD_QUINZENAL_HORA": "07:30",
            "OD_QUINZENAL_CICLO": "2",
            "OD_QUINZENAL_CADENCIA_DIAS": "7",
            "OD_QUINZENAL_FATIA_MB": "16",
        }))
        assert svc is not None
        assert svc.cfg.hora == "07:30"
        assert svc.cfg.ciclo_max == 2
        assert svc.cfg.cadencia_dias == 7
        assert svc.cfg.fatia_max == 16 * 1024 ** 2

    @pytest.mark.parametrize("hora", ["25:00", "10:99", "meia-noite", ""])
    def test_hora_invalida_vai_para_default(self, hora: str) -> None:
        svc = build_service(_env({
            "OD_OFFSITE_CHAT": "-1001", "OD_OFFSITE_TOKEN": "T",
            "OD_QUINZENAL_HORA": hora,
        }))
        assert svc is not None
        assert svc.cfg.hora == "05:00"

    def test_build_quinzenal_do_launcher(self, monkeypatch,
                                         tmp_path: Path) -> None:
        import runtime.launcher as launcher

        monkeypatch.setattr(launcher, "env", _env({
            "OD_OFFSITE_CHAT": "-1001", "OD_OFFSITE_TOKEN": "T",
            "OD_HD_ALVOS": f"Mídias={tmp_path}",
            "OD_REPO_ROOT": str(tmp_path / "repo"),
        }))
        svc = launcher.build_quinzenal()
        assert svc is not None and svc.cfg.nome == "quinzenal"

    def test_build_quinzenal_fora_quando_sem_chat(self, monkeypatch) -> None:
        import runtime.launcher as launcher

        monkeypatch.setattr(launcher, "env", _env({}))
        assert launcher.build_quinzenal() is None

    def test_build_quinzenal_contem_excecao(self, monkeypatch) -> None:
        """Exceção construtiva é contida: warn + None, boot segue."""
        import runtime.launcher as launcher

        def _estourar(nome: str, padrao: str = "") -> str:
            raise ValueError("env quebrado")

        monkeypatch.setattr(launcher, "env", _estourar)
        assert launcher.build_quinzenal() is None
