"""Verificador de units: o que está em `systemd/` mas o systemd não conhece.

Dois casos reais em 26/11 (`od-os-updater`, `od-io-probe`) ficaram `not-found`
por dias com a unit versionada — o sintoma só aparecia indiretamente (arquivo
velho → `latencia` degraded). Aqui a comparação é direta e barata.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from core import systemd_units as su


def _dir(tmp_path: Path, nomes: list[str]) -> Path:
    d = tmp_path / "systemd"
    d.mkdir()
    for n in nomes:
        (d / n).write_text("[Unit]\nDescription=x\n", encoding="utf-8")
    return d


def _fake_systemctl(monkeypatch, *, system: set[str], user: set[str] | None = None,
                    falhar: bool = False) -> None:
    def fake(cmd, **kwargs):
        if falhar:
            raise OSError("systemctl não existe")
        nomes = system if "--user" not in cmd else (user or set())
        saida = "".join(f"{n} enabled enabled\n" for n in sorted(nomes))
        return subprocess.CompletedProcess(cmd, 0, saida, "")

    monkeypatch.setattr(su.subprocess, "run", fake)
    su.limpar_cache()


def test_lista_units_do_repo_e_ignora_outros_arquivos(tmp_path: Path) -> None:
    d = _dir(tmp_path, ["a.service", "b.timer"])
    (d / "notas.txt").write_text("x", encoding="utf-8")
    assert su.units_do_repo(d) == ["a.service", "b.timer"]


def test_unit_versionada_mas_nao_instalada_aparece(
    monkeypatch, tmp_path: Path
) -> None:
    d = _dir(tmp_path, ["a.service", "b.timer", "c.service"])
    _fake_systemctl(monkeypatch, system={"a.service"}, user={"b.timer"})

    r = su.verificar(d, usar_cache=False)

    assert r["ok"] is False
    assert r["faltando"] == ["c.service"]
    assert r["total"] == 3


def test_tudo_instalado_entre_system_e_user(monkeypatch, tmp_path: Path) -> None:
    d = _dir(tmp_path, ["a.service", "b.timer"])
    _fake_systemctl(monkeypatch, system={"a.service"}, user={"b.timer"})

    r = su.verificar(d, usar_cache=False)

    assert r == {"ok": True, "faltando": [], "total": 2, "erro": ""}


def test_systemctl_ausente_nao_acusa_o_dono(monkeypatch, tmp_path: Path) -> None:
    """Sem `systemctl` não dá para afirmar que falta algo."""
    d = _dir(tmp_path, ["a.service"])
    _fake_systemctl(monkeypatch, system=set(), falhar=True)

    r = su.verificar(d, usar_cache=False)

    assert r["ok"] is False and r["faltando"] == []
    assert "indisponível" in r["erro"]


def test_cache_de_cinco_minutos_evita_systemctl_a_cada_health(
    monkeypatch, tmp_path: Path
) -> None:
    d = _dir(tmp_path, ["a.service"])
    chamadas: list[list[str]] = []

    def fake(cmd, **kwargs):
        chamadas.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, "a.service enabled enabled\n", "")

    monkeypatch.setattr(su.subprocess, "run", fake)
    su.limpar_cache()

    su.verificar(d, agora=1000.0)
    su.verificar(d, agora=1100.0)   # dentro dos 5 min → cache
    assert len(chamadas) == 2       # system + user, uma vez só

    su.verificar(d, agora=1000.0 + 301)  # expirou
    assert len(chamadas) == 4


def test_timers_corrigidos_nao_disparam_o_service_na_ativacao() -> None:
    """`Requires=` em timer faz o sistema rodar o serviço na ativação.

    Casos reais: `od-suplentes` reprovava em todo boot (corrigido 04/12) e
    `od-io-probe` disparava fora do `OnBootSec`; em 06/12 descobrimos que a
    sonda estava instalada DUAS vezes (system + user) e as duas rodavam a cada
    5 min brigando pelo mesmo `data/io_monitor.json.tmp` — a que perdesse levava
    `PermissionError` na gravação.

    Os demais timers (`od-pg-dump`, `od-os-updater`, `od-ociosidade`,
    `od-memory-consolidate`, `od-pg-restore`) ainda usam `Requires=`: é o mesmo
    padrão, mas fora do escopo deste lote (anotado no TODO, não silenciado).
    """
    raiz = Path(__file__).resolve().parent.parent / "systemd"
    for nome in ("od-suplentes.timer", "od-io-probe.timer"):
        linhas = [
            l.strip()
            for l in (raiz / nome).read_text(encoding="utf-8").splitlines()
            if not l.lstrip().startswith("#")
        ]
        assert not any(l.startswith("Requires=") for l in linhas), nome
        assert any(l.startswith("WantedBy=") for l in linhas), nome


def test_timer_dos_suplentes_nao_dispara_o_service_no_boot() -> None:
    """`Requires=` no timer disparava a sonda na hora do boot.

    Com Requires, ativar o timer (timers.target) ativa o serviço junto — e no
    boot o llama/kiwix ainda não responde: sonda reprovava e o journal ficava
    com "Failed to start od-suplentes.service" (reproduzido em 02/12 e 04/12;
    a prova foi stop/start do timer disparando o run, medido em 04/12 16:26).
    O run do boot vem do OnBootSec=10min, quando os serviços estão de pé.
    """
    timer = Path(__file__).resolve().parent.parent / "systemd" / "od-suplentes.timer"
    texto = timer.read_text(encoding="utf-8")
    # Só linhas de configuração: o comentário do próprio unit explica o defeito
    # e cita a diretiva (o systemd ignora tudo depois de '#').
    linhas = [l for l in texto.splitlines() if not l.lstrip().startswith("#")]
    assert not any(l.startswith("Requires=") for l in linhas)
    assert any(l == "OnBootSec=10min" for l in linhas)


def test_fsck_sem_bindsto_preserva_o_resto_da_unit() -> None:
    """`BindsTo=%i.device` é o que deixou o systemd matar o fsck da MIDIA.

    No boot de 04/12 o udev tirou o link by-uuid durante o `recovering
    journal` e o stop job chegou pela dependência: a unit morreu com TERM no
    meio do replay (systemd#43695) e, com `nofail`, a MIDIA ficou sem montar.
    O override em `systemd/` remove SÓ essa linha — se ele também perder
    `Conflicts=`, `TimeoutSec=infinity` ou o `ExecStart`, deixa de ser um
    override fiel da unit de fábrica.
    """
    unit = Path(__file__).resolve().parent.parent / "systemd" / "systemd-fsck@.service"
    linhas = [
        l.strip()
        for l in unit.read_text(encoding="utf-8").splitlines()
        if not l.lstrip().startswith("#")
    ]
    assert not any(l.startswith("BindsTo=") for l in linhas)
    assert "Conflicts=shutdown.target" in linhas
    assert "TimeoutSec=infinity" in linhas
    assert "ExecStart=/usr/lib/systemd/systemd-fsck %f" in linhas
    assert "DefaultDependencies=no" in linhas


def test_check_do_health_registra_status_degraded(monkeypatch, tmp_path: Path) -> None:
    from runtime import launcher

    class _Mon:
        def __init__(self) -> None:
            self.checks: dict = {}

        def register(self, nome, fn, critical=True):  # noqa: ANN001
            self.checks[nome] = (fn, critical)

    monkeypatch.setattr(
        su, "verificar",
        lambda *a, **k: {"ok": False, "faltando": ["x.service"], "total": 2,
                         "erro": ""},
    )
    mon = _Mon()
    launcher.register_units_health(mon)

    fn, critical = mon.checks["units_instaladas"]
    r = fn(mon)
    assert critical is False
    assert r["ok"] is False and r["status"] == "degraded"
    assert "x.service" in r["detail"] and "1 de 2" in r["detail"]


def test_timer_do_sync_semanal_e_domingo_20h_e_nao_dispara_no_boot() -> None:
    """Pedido do dono em 08/12: sininho todo domingo às 20h, e só nele.

    `Requires=` no timer ativaria o serviço junto com o timer (no boot) — o
    mesmo defeito do `od-suplentes` corrigido em 04/12. `Persistent=true` é o
    que cobre a máquina desligada no horário.
    """
    raiz = Path(__file__).resolve().parent.parent / "systemd"
    timer = (raiz / "od-sync-semanal.timer").read_text(encoding="utf-8")
    linhas = [l.strip() for l in timer.splitlines() if not l.lstrip().startswith("#")]

    assert "OnCalendar=Sun *-*-* 20:00:00" in linhas
    assert "Persistent=true" in linhas
    assert "Unit=od-sync-semanal.service" in linhas
    assert not any(l.startswith("Requires=") for l in linhas)
    assert any(l.startswith("WantedBy=") for l in linhas)

    servico = (raiz / "od-sync-semanal.service").read_text(encoding="utf-8")
    assert "tools/resumo_semanal.py" in servico
