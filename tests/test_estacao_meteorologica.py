"""
OMEGA DRAKON • TESTS
Módulo: tests/test_estacao_meteorologica.py
Descrição: Estação meteorológica (nº 20) — `tools/estacao_coletar.py`:
           leitura do `weather.forecast_casa` do Home Assistant (fonte do
           sistema, sem API externa nova), conversão de unidades para °C /
           km/h / hPa, tabela `estacao_leituras` (DDL PostgreSQL + prova real
           em SQLite em memória), deduplicação (sensor, ts), entrada futura
           dos sensores ESP e CLI. Nenhuma rede: o cliente do HA é injetado.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projetti
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from storage.database import Database, DatabaseError
from tools import estacao_coletar as ec


@dataclass
class _Estado:
    entity_id: str
    state: str = "unknown"
    attributes: dict[str, Any] = field(default_factory=dict)


class _ClienteFalso:
    """Mesmo contrato mínimo do HAClient usado pelo coletor."""

    def __init__(self, estados: list[_Estado]) -> None:
        self._estados = estados

    def list_states(self) -> list[_Estado]:
        return list(self._estados)


def _weather(**attrs: Any) -> _Estado:
    base = {
        "temperature": 31.6, "temperature_unit": "°C",
        "humidity": 69, "wind_speed": 9.0, "wind_speed_unit": "km/h",
        "pressure": 1012.5, "pressure_unit": "hPa",
    }
    base.update(attrs)
    return _Estado("weather.forecast_casa", "partlycloudy", base)


@pytest.fixture()
def db():
    database = Database()
    yield database
    database.close()


# ---------------------------------------------------------------------------
#  Leitura do Home Assistant
# ---------------------------------------------------------------------------

class TestBuscarHA:
    def test_le_weather_da_casa(self) -> None:
        quando = datetime(2027, 1, 1, 20, 45, tzinfo=timezone.utc)
        leitura = ec.buscar_ha(
            cliente=_ClienteFalso([_weather()]), agora=quando)
        assert leitura["ts"] == "2027-01-01T20:45:00+00:00"
        assert leitura["sensor"] == "weather.forecast_casa"
        assert leitura["origem"] == "internet"
        assert leitura["fonte"] == "home-assistant"
        assert leitura["temperatura_c"] == 31.6
        assert leitura["umidade_pct"] == 69.0
        assert leitura["vento_kmh"] == 9.0
        assert leitura["pressao_hpa"] == 1012.5
        assert leitura["condicao"] == "Parcialmente nublado"
        assert leitura["chuva_mm"] is None

    def test_sem_entidade_padrao_usa_primeira_weather(self) -> None:
        outra = _Estado("weather.outra_cidade", "sunny",
                        {"temperature": 20.0, "temperature_unit": "°C"})
        leitura = ec.buscar_ha(cliente=_ClienteFalso([outra]))
        assert leitura["sensor"] == "weather.outra_cidade"
        assert leitura["condicao"] == "Ensolarado"

    def test_entidade_inexistente_falha_alto(self) -> None:
        with pytest.raises(ec.ErroFonte, match="não existe"):
            ec.buscar_ha(cliente=_ClienteFalso([]))

    def test_entidade_sem_leitura_falha_alto(self) -> None:
        with pytest.raises(ec.ErroFonte, match="sem leitura"):
            ec.buscar_ha(cliente=_ClienteFalso([_Estado(
                "weather.forecast_casa", "unavailable", {})]))

    def test_sem_temperatura_falha_alto(self) -> None:
        with pytest.raises(ec.ErroFonte, match="sem temperatura"):
            ec.buscar_ha(cliente=_ClienteFalso([_weather(
                temperature=None)]))

    def test_ha_fora_do_ar_falha_alto(self) -> None:
        class _Caiu:
            def list_states(self):
                raise OSError("connection refused")

        with pytest.raises(ec.ErroFonte, match="indisponível"):
            ec.buscar_ha(cliente=_Caiu())

    def test_sem_credenciais_falha_alto(self, monkeypatch, tmp_path) -> None:
        monkeypatch.delenv("HA_URL", raising=False)
        monkeypatch.delenv("HA_TOKEN", raising=False)
        monkeypatch.setenv("OD_HA_CREDENTIALS", str(tmp_path / "nao_existe.json"))
        with pytest.raises(ec.ErroFonte, match="HA_URL ausente"):
            ec.buscar_ha()

    def test_credenciais_do_ambiente_tem_precedencia(
            self, monkeypatch, tmp_path) -> None:
        cred = tmp_path / "iot.json"
        cred.write_text(json.dumps({"base_url": "http://arquivo:8123",
                                    "token": "tok-arquivo"}), encoding="utf-8")
        monkeypatch.setenv("HA_URL", "http://ambiente:8123")
        monkeypatch.setenv("HA_TOKEN", "tok-ambiente")
        monkeypatch.setenv("OD_HA_CREDENTIALS", str(cred))
        assert ec._ler_env_ou_arquivo() == ("http://ambiente:8123",
                                            "tok-ambiente")

    def test_credenciais_caem_no_arquivo(self, monkeypatch, tmp_path) -> None:
        cred = tmp_path / "iot.json"
        cred.write_text(json.dumps({"base_url": "http://arquivo:8123",
                                    "token": "tok-arquivo"}), encoding="utf-8")
        monkeypatch.delenv("HA_URL", raising=False)
        monkeypatch.delenv("HA_TOKEN", raising=False)
        monkeypatch.setenv("OD_HA_CREDENTIALS", str(cred))
        assert ec._ler_env_ou_arquivo() == ("http://arquivo:8123",
                                            "tok-arquivo")


# ---------------------------------------------------------------------------
#  Conversão de unidades
# ---------------------------------------------------------------------------

class TestUnidades:
    def test_temperatura_fahrenheit_vira_celsius(self) -> None:
        assert ec.converter_temperatura(68.0, "°F") == 20.0
        assert ec.converter_temperatura(293.15, "K") == 20.0
        assert ec.converter_temperatura(31.6, "°C") == 31.6
        assert ec.converter_temperatura(31.6, None) == 31.6
        assert ec.converter_temperatura(None, "°C") is None

    def test_vento_ms_vira_kmh(self) -> None:
        assert ec.converter_vento(2.5, "m/s") == 9.0
        assert ec.converter_vento(10.0, "mph") == 16.09
        assert ec.converter_vento(5.0, "kn") == 9.26
        assert ec.converter_vento(9.0, "km/h") == 9.0

    def test_pressao_unidades_viram_hpa(self) -> None:
        assert ec.converter_pressao(101250.0, "Pa") == 1012.5
        assert ec.converter_pressao(29.9, "inHg") == 1012.53
        assert ec.converter_pressao(1012.5, "hPa") == 1012.5

    def test_fahrenheit_no_ha_chega_em_celsius(self) -> None:
        leitura = ec.buscar_ha(cliente=_ClienteFalso([_weather(
            temperature=77.0, temperature_unit="°F",
            wind_speed=10.0, wind_speed_unit="m/s")]))
        assert leitura["temperatura_c"] == 25.0
        assert leitura["vento_kmh"] == 36.0


# ---------------------------------------------------------------------------
#  Tabela estacao_leituras
# ---------------------------------------------------------------------------

class TestTabela:
    def test_ddl_postgres_tem_chave_fuso_sensor_unico_e_indice(self) -> None:
        criar, indice = ec._ddl("postgres")
        assert "CREATE TABLE IF NOT EXISTS estacao_leituras" in criar
        assert "bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY" in criar
        assert "ts timestamptz NOT NULL" in criar
        assert "sensor text NOT NULL" in criar
        assert "origem text NOT NULL CHECK (origem IN ('internet', 'esp'))" in criar
        assert "temperatura_c real" in criar and "umidade_pct real" in criar
        assert "UNIQUE (sensor, ts)" in criar
        assert "criado_em timestamptz NOT NULL DEFAULT now()" in criar
        assert "estacao_leituras_ts_idx" in indice

    def test_garantir_tabela_idempotente_e_colunas(self, db) -> None:
        ec.garantir_tabela(db)
        ec.garantir_tabela(db)  # segunda vez não quebra
        nomes = [c["name"] for c in db.table_info("estacao_leituras")]
        assert nomes[:3] == ["id", "ts", "sensor"]
        for col in ("origem", "temperatura_c", "umidade_pct", "vento_kmh",
                    "chuva_mm", "pressao_hpa", "codigo_tempo", "condicao",
                    "fonte", "criado_em"):
            assert col in nomes
        indice = db.scalar(
            "SELECT name FROM sqlite_master WHERE type='index' "
            "AND name='estacao_leituras_ts_idx'")
        assert indice == "estacao_leituras_ts_idx"

    def test_coletar_grava_e_nao_duplica(self, db) -> None:
        agora = datetime(2027, 1, 1, 20, 0, tzinfo=timezone.utc)
        cliente = _ClienteFalso([_weather()])
        rel = ec.coletar(db, cliente=cliente, agora=agora)
        assert rel["ok"] is True and rel["inserida"] is True
        assert rel["total"] == 1
        # mesma leitura (mesmo sensor e ts) não vira linha nova
        rel2 = ec.coletar(db, cliente=cliente, agora=agora)
        assert rel2["inserida"] is False and rel2["total"] == 1
        linha = db.query("SELECT * FROM estacao_leituras")[0]
        assert linha["sensor"] == "weather.forecast_casa"
        assert linha["origem"] == "internet"
        assert linha["temperatura_c"] == 31.6
        assert linha["condicao"] == "Parcialmente nublado"
        # 01/01/2027: leitura IGUAL em outro horário também não vira linha
        # (o timer roda a cada 10 min; só muda o banco quando o valor muda).
        rel3 = ec.coletar(db, cliente=cliente,
                          agora=agora.replace(hour=21))
        assert rel3["inserida"] is False
        assert rel3["motivo"] == "sem_mudanca"
        assert rel3["total"] == 1
        # mudou a temperatura → grava linha nova
        cliente_quente = _ClienteFalso([_weather(temperature=32.0)])
        rel4 = ec.coletar(db, cliente=cliente_quente,
                          agora=agora.replace(hour=22))
        assert rel4["inserida"] is True and rel4["total"] == 2
        assert rel4["motivo"] is None

    def test_origem_fora_do_dominio_recusada(self, db) -> None:
        ec.garantir_tabela(db)
        with pytest.raises(DatabaseError):
            ec.inserir_leitura(db, {
                "ts": "2027-01-01T20:00:00+00:00",
                "sensor": "x", "origem": "satelite",
                "temperatura_c": 20.0,
            })

    def test_registrar_leitura_esp(self, db) -> None:
        assert ec.registrar_leitura_esp(
            db, "esp32-01", temperatura_c=24.5, umidade_pct=55.0,
            ts="2027-01-02T12:00:00+00:00") is True
        linha = db.query("SELECT * FROM estacao_leituras")[0]
        assert linha["sensor"] == "esp32-01"
        assert linha["origem"] == "esp"
        assert linha["temperatura_c"] == 24.5
        assert linha["umidade_pct"] == 55.0
        # sem medida nenhuma não grava
        with pytest.raises(ValueError, match="pelo menos uma medida"):
            ec.registrar_leitura_esp(db, "esp32-01")
        with pytest.raises(ValueError, match="sensor obrigatório"):
            ec.registrar_leitura_esp(db, " ", temperatura_c=20.0)
        # mesma leitura do sensor ESP não duplica linha nova
        assert ec.registrar_leitura_esp(
            db, "esp32-01", temperatura_c=24.5, umidade_pct=55.0,
            ts="2027-01-02T12:10:00+00:00") is False
        # mudou a umidade → grava
        assert ec.registrar_leitura_esp(
            db, "esp32-01", temperatura_c=24.5, umidade_pct=56.0,
            ts="2027-01-02T12:20:00+00:00") is True
        assert db.scalar("SELECT COUNT(*) FROM estacao_leituras") == 2

    def test_leitura_mudou_compara_os_campos_medidos(self) -> None:
        base = {"temperatura_c": 30.0, "umidade_pct": 60.0,
                "vento_kmh": 5.0, "chuva_mm": None, "pressao_hpa": 1010.0,
                "codigo_tempo": None, "condicao": "Nublado"}
        assert ec.leitura_mudou(base, None) is True
        assert ec.leitura_mudou(dict(base), dict(base)) is False
        assert ec.leitura_mudou(dict(base, temperatura_c=30.1), base) is True
        assert ec.leitura_mudou(dict(base, condicao="Chuva"), base) is True
        assert ec.leitura_mudou(dict(base, chuva_mm=1.0), base) is True

    def test_listar_leituras_ordem_cronologica_e_limite(self, db) -> None:
        ec.registrar_leitura_esp(db, "esp32-01", temperatura_c=20.0,
                                 ts="2027-01-02T12:00:00+00:00")
        ec.registrar_leitura_esp(db, "esp32-01", temperatura_c=21.0,
                                 ts="2027-01-02T12:10:00+00:00")
        ec.registrar_leitura_esp(db, "esp32-01", temperatura_c=22.0,
                                 ts="2027-01-02T12:20:00+00:00")
        todas = ec.listar_leituras(db)
        assert [r["temperatura_c"] for r in todas] == [20.0, 21.0, 22.0]
        assert todas[0]["ts"] == "2027-01-02T12:00:00+00:00"
        ultimas = ec.listar_leituras(db, limite=2)
        assert [r["temperatura_c"] for r in ultimas] == [21.0, 22.0]


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------

class TestCLI:
    def test_main_json_grava_no_sqlite_e_sai_zero(
            self, tmp_path: Path, monkeypatch, capsys) -> None:
        monkeypatch.setattr(ec, "buscar_ha", lambda **k: {
            "ts": "2027-01-01T20:00:00+00:00", "sensor": "weather.forecast_casa",
            "origem": "internet", "temperatura_c": 30.0, "umidade_pct": 60.0,
            "vento_kmh": 5.0, "chuva_mm": None, "pressao_hpa": 1010.0,
            "codigo_tempo": None, "condicao": "Nublado",
            "fonte": "home-assistant"})
        rc = ec.main(["--db", str(tmp_path / "estacao.db"), "--json"])
        assert rc == 0
        saida = json.loads(capsys.readouterr().out)
        assert saida["ok"] is True and saida["total"] == 1
        banco = Database(str(tmp_path / "estacao.db"))
        try:
            assert banco.scalar("SELECT COUNT(*) FROM estacao_leituras") == 1
        finally:
            banco.close()

    def test_main_falha_sai_um_com_motivo(self, tmp_path, monkeypatch,
                                          capsys) -> None:
        def _falha(**k):
            raise ec.ErroFonte("Home Assistant indisponível: boom")

        monkeypatch.setattr(ec, "buscar_ha", _falha)
        rc = ec.main(["--db", str(tmp_path / "estacao.db"), "--json"])
        assert rc == 1
        saida = json.loads(capsys.readouterr().out)
        assert saida["ok"] is False and "indisponível" in saida["erro"]


# ---------------------------------------------------------------------------
#  Units systemd
# ---------------------------------------------------------------------------

class TestSystemd:
    def _ler(self, nome: str) -> list[str]:
        raiz = Path(__file__).resolve().parent.parent / "systemd"
        return [
            l.strip()
            for l in (raiz / nome).read_text(encoding="utf-8").splitlines()
            if not l.lstrip().startswith("#")
        ]

    def test_timer_10min_sem_requires_e_com_wantedby(self) -> None:
        linhas = self._ler("od-estacao-coletar.timer")
        assert "Unit=od-estacao-coletar.service" in linhas
        assert "OnBootSec=5min" in linhas
        assert "OnUnitActiveSec=10min" in linhas
        assert "WantedBy=timers.target" in linhas
        assert not any(l.startswith("Requires=") for l in linhas)

    def test_service_roda_a_ferramenta_com_env(self) -> None:
        linhas = self._ler("od-estacao-coletar.service")
        assert "Type=oneshot" in linhas
        assert "EnvironmentFile=-/home/alex/OmegaDrakon/.env" in linhas
        assert ("ExecStart=/home/alex/OmegaDrakon/.venv/bin/python "
                "tools/estacao_coletar.py --json") in linhas
