"""
OMEGA DRAKON • TESTS
Módulo: tests/test_observabilidade.py
Descrição: Guarda da stack de observabilidade implantada em 30/11/2026
           (item do TODO nº 636/637 — OTel Collector + dashboards + alertas).

           São 6 serviços no docker/tools-compose.yaml (otel-collector,
           prometheus, grafana, tempo, loki, promtail) + um punhado de
           YAMLs de provisioning. Nenhum deles roda em CI (docker não é
           garantido), mas um YAML editado à mão pode quebrar silenciosamente
           — e o Grafana só valida o provisioning quando sobe (regra
           inválida derruba o boot, sonda real de 30/11). Estes testes pegam
           o que dá para pegar estático:

             1. compose: serviços presentes, restart, topologia host,
                montagens de provisioning, retenções, segredos via env;
             2. prometheus.yml: scrape do /metrics com bearer_token_file;
             3. collector: pipelines completos e remote write p/ o host;
             4. promtail: filtro de unidades od-* no journal;
             5. grafana: contact point com $VAR (não literal), regras de
                alerta com os 6 uids, dashboards JSON válidos e uid de
                datasource batendo com o provisionado.

Interface Viva: Nicky Virthy
Arquiteto: Alex Projetti
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parent.parent
DOCKER = RAIZ / "docker"
COMPOSE = DOCKER / "tools-compose.yaml"

SERVICIOS_OBS = (
    "otel-collector",
    "tempo",
    "loki",
    "prometheus",
    "grafana",
    "promtail",
)


@pytest.fixture(scope="module")
def compose() -> dict:
    """tools-compose.yaml parseado (YAML válido é pré-condição)."""
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def services(compose) -> dict:
    return compose["services"]


@pytest.fixture(scope="module")
def config_collector() -> dict:
    return yaml.safe_load(
        (DOCKER / "otel-collector-config.yaml").read_text(encoding="utf-8")
    )


@pytest.fixture(scope="module")
def config_prometheus() -> dict:
    return yaml.safe_load((DOCKER / "prometheus.yml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def config_promtail() -> dict:
    return yaml.safe_load((DOCKER / "promtail.yaml").read_text(encoding="utf-8"))


# ===========================================================================
# 1. Compose — os 6 serviços da stack
# ===========================================================================

class TestComposeObservabilidade:

    def test_todos_os_servicos_existem(self, services) -> None:
        faltando = [s for s in SERVICIOS_OBS if s not in services]
        assert not faltando, f"serviços ausentes do compose: {faltando}"

    def test_restart_unless_stopped(self, services) -> None:
        # Nada de `on-failure` aqui: a stack precisa voltar sozinha no reboot
        # (mesma régua do resto do compose).
        for nome in SERVICIOS_OBS:
            assert services[nome].get("restart") == "unless-stopped", nome

    def test_prometheus_em_network_host(self, services) -> None:
        """Prometheus na rede da máquina para raspar a API loopback-only."""
        prom = services["prometheus"]
        assert prom.get("network_mode") == "host"
        # host net não usa `ports` — publicar seria contradição
        assert "ports" not in prom, "prometheus host não deve publicar porta"

    def test_collector_e_grafana_em_network_host(self, services) -> None:
        """Collector/Grafana na rede do host — firewall bloqueia container→host.

        Medido em 01/12: de um container limpo na mesma rede, host.docker.internal,
        o gateway e as portas publicadas dão timeout. Com bridge + extra_hosts
        o remote write e as consultas do Grafana falhavam; em host net tudo é
        127.0.0.1. Sem `ports`: host net não publica.
        """
        for nome in ("otel-collector", "grafana"):
            assert services[nome].get("network_mode") == "host", nome
            assert "ports" not in services[nome], nome
            assert "extra_hosts" not in services[nome], nome

    def test_retencao_prometheus_no_command(self, services) -> None:
        cmd = services["prometheus"]["command"]
        assert any("retention.time" in c for c in cmd), cmd
        assert any("retention.size" in c for c in cmd), cmd

    def test_grafana_monta_todo_o_provisioning(self, services) -> None:
        vols = services["grafana"]["volumes"]
        for alvo in (
            "/etc/grafana/provisioning/datasources/datasources.yaml",
            "/etc/grafana/provisioning/alerting/contact-points.yaml",
            "/etc/grafana/provisioning/alerting/alert-rules.yaml",
            "/etc/grafana/provisioning/dashboards/dashboards.yaml",
            "/etc/grafana/provisioning/dashboards-json",
        ):
            assert any(v.split(":")[1] == alvo for v in vols), alvo

    def test_grafana_sem_plugin_de_internet(self, services) -> None:
        # GF_INSTALL_PLUGINS baixava do Grafana Cloud em CADA boot —
        # contra o princípio offline do espelho (removido em 30/11).
        env = services["grafana"].get("environment") or []
        assert not any("GF_INSTALL_PLUGINS" in e for e in env)

    def test_tempo_publica_otlp_para_o_collector(self, services) -> None:
        # 14318 porque o 4318 do host é o receiver do collector (host net).
        portas = services["tempo"].get("ports") or []
        assert "127.0.0.1:14318:4318" in portas, portas

    def test_grafana_escuta_so_na_lan(self, services) -> None:
        # 0.0.0.0 incluiria a tailnet, que exige ordem explícita.
        env = services["grafana"]["environment"]
        assert "GF_SERVER_HTTP_ADDR=192.168.0.205" in env, env

    def test_promtail_monta_journal_e_positions(self, services) -> None:
        vols = services["promtail"]["volumes"]
        assert any("/var/log/journal" in v and v.endswith(":ro") for v in vols)
        assert any("promtail.yaml" in v for v in vols)

    def test_segredos_somente_por_env(self, services) -> None:
        # Regra do dono: nada de senha literal no repo. As chaves sensíveis
        # do compose usam interpolação com `:?` (falha alto se faltar no .env).
        graf = services["grafana"]["environment"]
        senha = [e for e in graf if "GRAFANA_ADMIN_PASSWORD" in e]
        assert senha and "${GRAFANA_ADMIN_PASSWORD:?" in senha[0], senha
        for e in graf:
            if "TELEGRAM_BOT_TOKEN" in e:
                assert "${" in e, f"segredo sem interpolação: {e}"


# ===========================================================================
# 2. Prometheus — scrape do /metrics do od-core
# ===========================================================================

class TestPrometheus:

    @pytest.fixture(autouse=True)
    def _config(self, config_prometheus) -> None:
        self.config = config_prometheus

    def test_job_od_core_raspando_loopback(self) -> None:
        jobs = {j["job_name"]: j for j in self.config["scrape_configs"]}
        assert "od-core" in jobs, jobs.keys()
        alvo = jobs["od-core"]["static_configs"][0]["targets"][0]
        assert alvo == "localhost:8000"
        assert jobs["od-core"]["metrics_path"] == "/metrics"

    def test_scrape_com_bearer_token_file(self) -> None:
        # Credencial fora do repo: arquivo montado em od_api_key, lido pelo
        # próprio Prometheus (o od-core aceita a OD_API_KEY em Bearer).
        jobs = {j["job_name"]: j for j in self.config["scrape_configs"]}
        assert jobs["od-core"]["bearer_token_file"] == (
            "/etc/prometheus/od_api_key"
        )


# ===========================================================================
# 3. Collector — pipelines e exportadores
# ===========================================================================

class TestCollector:

    @pytest.fixture(autouse=True)
    def _config(self, config_collector) -> None:
        self.config = config_collector

    def test_pipelines_completos(self) -> None:
        pipes = self.config["service"]["pipelines"]
        assert set(pipes) == {"traces", "metrics", "logs"}
        for nome, pipe in pipes.items():
            assert pipe["receivers"], nome
            assert pipe["exporters"], nome

    def test_exporters_apontam_para_os_servicos(self) -> None:
        exp = self.config["exporters"]
        # Traces → Tempo (4318 publicado em 127.0.0.1:14318); logs → Loki
        # (3100 publicado em 127.0.0.1); metrics → remote write do
        # Prometheus. Tudo em loopback: collector e Prometheus em host net
        # e Tempo/Loki com porta publicada em 127.0.0.1.
        assert "otlphttp/tempo" in exp, exp.keys()
        assert exp["otlphttp/tempo"]["endpoint"] == "http://127.0.0.1:14318"
        assert "127.0.0.1:3100" in exp["otlphttp/loki"]["endpoint"]
        rw = exp.get("prometheusremotewrite", {})
        assert "127.0.0.1:9090" in rw.get("endpoint", ""), rw
        for nome in ("otlphttp/tempo", "otlphttp/loki"):
            assert "host.docker.internal" not in exp[nome]["endpoint"], nome

    def test_exportadores_com_retry(self) -> None:
        # retry_on_failure é dos EXPORTERS (exporterhelper), não processor:
        # segura o batch quando o destino reinicia — sem ele, a primeira
        # falha descarta dados. Sonda de 30/11: como processor dava
        # "unknown type" no validate da 0.165.0.
        for nome in ("otlphttp/tempo", "otlphttp/loki", "prometheusremotewrite"):
            retry = self.config["exporters"][nome].get("retry_on_failure", {})
            assert retry.get("enabled") is True, nome
            assert retry.get("max_elapsed_time"), nome


# ===========================================================================
# 4. Promtail — journal só das unidades od-*
# ===========================================================================

class TestPromtail:

    @pytest.fixture(autouse=True)
    def _config(self, config_promtail) -> None:
        self.config = config_promtail

    def test_cliente_aponta_para_loki(self) -> None:
        url = self.config["clients"][0]["url"]
        assert url.startswith("http://loki:3100/loki/api/v1/push")

    def test_journal_filtrado_para_od(self) -> None:
        scrape = self.config["scrape_configs"][0]
        assert scrape["journal"]["path"] == "/var/log/journal"
        keeps = [
            r for r in scrape.get("relabel_configs", [])
            if r.get("action") == "keep"
        ]
        assert keeps, "sem keep o journal inteiro (kernel/cron) vai pro Loki"
        regex = keeps[0]["regex"]
        assert re.fullmatch(regex, "od-core.service")
        assert not re.fullmatch(regex, "cron.service")


# ===========================================================================
# 5. Grafana — contact point, regras de alerta, dashboards
# ===========================================================================

class TestGrafanaProvisioning:

    def test_contact_point_usa_env_nao_literal(self) -> None:
        txt = (DOCKER / "grafana-alerting-contact-points.yaml").read_text(
            encoding="utf-8"
        )
        cfg = yaml.safe_load(txt)
        recv = cfg["contactPoints"][0]["receivers"][0]
        assert recv["type"] == "telegram"
        # Chaves em MINÚSCULO (`bottoken`/`chatid`), como no file-provisioning
        # do Grafana 11. Medido ao vivo em 01/12: com `botToken`/`chatId` o
        # contact point aparece na API mas o Alertmanager recusa aplicá-lo
        # ("could not find Bot Token in settings") e nenhum alerta sai.
        assert recv["settings"]["bottoken"] == "$TELEGRAM_BOT_TOKEN"
        assert "botToken" not in recv["settings"]
        # chatid é LITERAL de propósito: "$VAR" numérico expande para número
        # e o Grafana exige string (derruba o boot); aspas no env salvam o
        # boot mas o Telegram responde 400 (sondas de 30/11). Chat-id é
        # endereço de destino, não credencial — precisa ser dígito puro.
        chat = recv["settings"]["chatid"]
        assert isinstance(chat, str) and chat.isdigit(), chat
        assert "chatId" not in recv["settings"]
        # Nada de token literal (formato 123456:ABC-...)
        assert not re.search(r'\d{6,}:[A-Za-z0-9_-]{20,}', txt)

    def test_rota_manda_tudo_para_o_telegram(self) -> None:
        cfg = yaml.safe_load(
            (DOCKER / "grafana-alerting-contact-points.yaml").read_text(
                encoding="utf-8"
            )
        )
        pol = cfg["policies"][0]
        assert pol["receiver"] == "telegram-dono"

    def test_regras_de_alerta_presentes(self) -> None:
        cfg = yaml.safe_load(
            (DOCKER / "grafana-alerting-rules.yaml").read_text(encoding="utf-8")
        )
        regras = cfg["groups"][0]["rules"]
        uids = {r["uid"] for r in regras}
        # p95, erros, cache, memória, disco, scrape — o escopo do TODO 637
        esperado = {
            "od-p95-http", "od-erros-api", "od-cache-ocioso",
            "od-memoria", "od-disco", "od-core-offline",
        }
        assert esperado <= uids, esperado - uids
        for r in regras:
            # A (query) → B (reduce) → C (threshold): o threshold exige uma
            # única série numérica e é o formato canônico do Grafana 11.
            # Sem o reduce/condições completas o provisionamento aceita mas a
            # avaliação falha ("invalid format of evaluation results", 01/12).
            assert r["condition"] == "C", r["uid"]
            assert r["for"], f"{r['uid']} sem janela `for` (dispara no ruído)"
            # Falha de consulta (datasource inalcançável) não é incidente:
            # com `Alerting` as 6 regras viram alerta falso e inundam o
            # Telegram a cada group_interval (medido em 01/12).
            assert r["execErrState"] == "Error", r["uid"]
            refs = {d["refId"] for d in r["data"]}
            assert refs == {"A", "B", "C"}, (r["uid"], refs)
            reduz = next(d for d in r["data"] if d["refId"] == "B")
            assert reduz["model"]["type"] == "reduce", r["uid"]
            limiar = next(d for d in r["data"] if d["refId"] == "C")
            assert limiar["model"]["type"] == "threshold", r["uid"]
            assert limiar["model"]["expression"] == "B", r["uid"]
            conds = limiar["model"]["conditions"]
            assert len(conds) == 1 and conds[0]["type"] == "query", r["uid"]
            assert conds[0]["query"]["params"] == ["B"], r["uid"]
            assert conds[0]["operator"]["type"] == "and", r["uid"]

    def test_dashboards_json_validos_e_uids_consistentes(self) -> None:
        dss = yaml.safe_load(
            (DOCKER / "grafana-datasources.yaml").read_text(encoding="utf-8")
        )
        uids_ds = {d["uid"] for d in dss["datasources"]}
        arquivos = sorted((DOCKER / "grafana-dashboards").glob("*.json"))
        assert arquivos, "nenhum dashboard provisionado"
        for arq in arquivos:
            painel = json.loads(arq.read_text(encoding="utf-8"))
            assert painel["uid"] and painel["title"]
            for p in painel["panels"]:
                uid = p.get("datasource", {}).get("uid")
                if uid:
                    assert uid in uids_ds, (arq.name, uid, uids_ds)

    def test_provider_dos_dashboards_existe(self) -> None:
        cfg = yaml.safe_load(
            (DOCKER / "grafana-dashboards.yaml").read_text(encoding="utf-8")
        )
        prov = cfg["providers"][0]
        assert prov["type"] == "file"
        assert prov["options"]["path"] == (
            "/etc/grafana/provisioning/dashboards-json"
        )
