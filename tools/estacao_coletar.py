#!/usr/bin/env python3
"""OMEGA DRAKON • FERRAMENTA
Módulo: tools/estacao_coletar.py
Descrição: Estação meteorológica (nº 20) — começa com os dados da INTERNET
           que o Home Assistant já recebe (entidade `weather.forecast_casa`)
           e guarda tudo no banco de dados do sistema (PostgreSQL do
           OD_DB_URL, tabela `estacao_leituras`). No futuro os sensores ESP
           entram pela MESMA tabela, com `origem='esp'` e o identificador do
           sensor na coluna `sensor`.

Por que existe (ordem do dono, 01/01/2027):
    "estação meteorologica vai depender dos sensores. voce pode iniciar
     criando com os dados da internet e no futuro vamos adicionado os
     sensores esp. tudo guardado no banco de dados do sistema"
    e, em seguida: "temos o Home Assistant no sistema, porque pede
     informação de outra fonte" — a fonte é o HA (já integrado, mesma
     entidade do card do tempo e da action `ha_weather`), não uma API
     externa nova.

    O schema antigo `estacao.dados` (14.497 linhas, sensor Arduino Uno)
    foi retirado para backup em 20/12/2026 por ordem do dono. A estação
    renasce do zero com os campos certos: id, data/hora com fuso, sensor
    com identificador, temperatura em °C, umidade em % — mais vento,
    chuva, pressão e condição. Sem colunas em Fahrenheit (derivável) e
    sem chave ausente.

Tabela `estacao_leituras` (schema public, o mesmo das demais do sistema):
    id            bigint identity, chave primária
    ts            timestamptz NOT NULL — instante da coleta (UTC gravado)
    sensor        text NOT NULL — entity_id do HA ('weather.forecast_casa')
                  ou id do sensor ESP no futuro
    origem        text NOT NULL — 'internet' (previsão recebida pelo HA)
                  ou 'esp' (sensor físico)
    temperatura_c real, umidade_pct real, vento_kmh real, chuva_mm real,
    pressao_hpa real, codigo_tempo smallint, condicao text, fonte text
    criado_em     timestamptz NOT NULL DEFAULT now()
    UNIQUE (sensor, ts) + índice em ts — repetir a mesma leitura não duplica.

Fonte: Home Assistant REST API (`/api/states`), com as MESMAS credenciais
do sistema (`HA_URL`/`HA_TOKEN` do ambiente ou `config/iot_credentials.json`,
pela ordem: ambiente → arquivo). Lê os atributos de `weather.forecast_casa`
(temperatura, umidade, vento, pressão, condição) e converte para as
unidades da tabela quando o HA usa outra (ex.: °F → °C, m/s → km/h).

Uso:
    python3 tools/estacao_coletar.py                # coleta e grava (Postgres)
    python3 tools/estacao_coletar.py --json         # saída de máquina (timer)
    python3 tools/estacao_coletar.py --db /tmp/x.db # SQLite (sandbox/teste)
    python3 tools/estacao_coletar.py --entidade weather.forecast_casa

Rodado de hora em hora pelo timer `od-estacao-coletar.timer` (systemd/).
Falha do HA/banco sai com código 1 e motivo no journal — não inventa
leitura.

Interface Viva: Nicky Virthy
Arquiteto: Alex Projetti
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from storage.database import BACKEND_POSTGRES, Database, DatabaseError  # noqa: E402

#: Entidade do HA com o clima da casa (a mesma do card e da action ha_weather).
ENTIDADE_PADRAO = os.environ.get(
    "OD_ESTACAO_ENTIDADE", "weather.forecast_casa")
CREDENCIAIS_PADRAO = RAIZ / "config" / "iot_credentials.json"

PROVEDOR_HA = "home-assistant"
TIMEOUT_S = 10.0
TABELA = "estacao_leituras"
COLUNAS = (
    "ts", "sensor", "origem", "temperatura_c", "umidade_pct",
    "vento_kmh", "chuva_mm", "pressao_hpa", "codigo_tempo", "condicao",
    "fonte",
)
#: Campos que definem uma MUDANÇA (ordem do dono, 01/01/2027: "só grava se
#: for diferente"). Se a leitura nova tem os mesmos valores da última do
#: sensor, não entra linha nova no banco.
CAMPOS_MEDIDOS = (
    "temperatura_c", "umidade_pct", "vento_kmh", "chuva_mm",
    "pressao_hpa", "codigo_tempo", "condicao",
)
#: Colunas devolvidas para a página/API da estação.
COLUNAS_API = (
    "ts", "sensor", "origem", "temperatura_c", "umidade_pct",
    "vento_kmh", "chuva_mm", "pressao_hpa", "codigo_tempo", "condicao",
    "fonte",
)

#: Condição do HA (`weather.*` state) → texto curto em pt-BR (mesmo mapa do
#: card do tempo em integrations/api/server.py).
CONDICOES_HA = {
    "clear-night": "Noite limpa",
    "cloudy": "Nublado",
    "fog": "Nevoeiro",
    "hail": "Granizo",
    "lightning": "Trovoadas",
    "lightning-rainy": "Chuva com trovoadas",
    "partlycloudy": "Parcialmente nublado",
    "pouring": "Chuva forte",
    "rainy": "Chuva",
    "snowy": "Neve",
    "snowy-rainy": "Neve com chuva",
    "sunny": "Ensolarado",
    "windy": "Ventoso",
    "windy-variant": "Ventoso com nuvens",
    "exceptional": "Excepcional",
    "unknown": "Desconhecida",
}


class ErroFonte(RuntimeError):
    """O Home Assistant (ou a fonte) não entregou uma leitura válida."""


def descricao_condicao(estado: Any) -> Optional[str]:
    """Estado do HA (`partlycloudy`) → texto pt-BR."""
    texto = str(estado or "").strip()
    if not texto or texto in ("unavailable", "unknown"):
        return None if texto != "unknown" else CONDICOES_HA["unknown"]
    return CONDICOES_HA.get(texto, texto.replace("_", " ").capitalize())


def _float(valor: Any) -> Optional[float]:
    return None if valor is None or valor == "" else float(valor)


def converter_temperatura(valor: Any, unidade: Any) -> Optional[float]:
    """Temperatura do HA → °C (°F e K são convertidos; C/ausente fica igual)."""
    v = _float(valor)
    if v is None:
        return None
    u = str(unidade or "°C").strip().lower()
    if u in ("°f", "f", "fahrenheit"):
        v = (v - 32.0) * 5.0 / 9.0
    elif u in ("k", "kelvin"):
        v = v - 273.15
    return round(v, 2)


def converter_vento(valor: Any, unidade: Any) -> Optional[float]:
    """Vento do HA → km/h (m/s, mph e nós são convertidos)."""
    v = _float(valor)
    if v is None:
        return None
    u = str(unidade or "km/h").strip().lower()
    if u in ("m/s", "mps"):
        v = v * 3.6
    elif u in ("mph", "mi/h"):
        v = v * 1.609344
    elif u in ("kn", "kt", "nós", "nos"):
        v = v * 1.852
    return round(v, 2)


def converter_pressao(valor: Any, unidade: Any) -> Optional[float]:
    """Pressão do HA → hPa (Pa, inHg, psi e mmHg são convertidos)."""
    v = _float(valor)
    if v is None:
        return None
    u = str(unidade or "hPa").strip().lower()
    if u == "pa":
        v = v / 100.0
    elif u in ("inhg", "in"):
        v = v * 33.8639
    elif u == "psi":
        v = v * 68.9476
    elif u == "mmhg":
        v = v * 1.33322
    return round(v, 2)


def _ts_agora(agora: Optional[datetime] = None) -> str:
    dt = agora or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _ler_env_ou_arquivo() -> tuple[str, str]:
    """(base_url, token) do HA: ambiente primeiro, depois o iot_credentials."""
    base = (os.environ.get("HA_URL") or "").strip()
    token = (os.environ.get("HA_TOKEN") or "").strip()
    caminho = Path(os.environ.get("OD_HA_CREDENTIALS") or CREDENCIAIS_PADRAO)
    if (not base or not token) and caminho.exists():
        try:
            dados = json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            dados = {}
        base = base or str(dados.get("base_url") or "").strip()
        token = token or str(dados.get("token") or "").strip()
    return base, token


def _cliente_padrao() -> Any:
    from integrations.homeassistant import HAClient, HACredentials

    base, token = _ler_env_ou_arquivo()
    if not base:
        raise ErroFonte("HA_URL ausente (ambiente e config/iot_credentials.json)")
    try:
        creds = HACredentials(base_url=base, token=token)
        creds.validate()
        return HAClient(creds, timeout=TIMEOUT_S)
    except ValueError as exc:
        raise ErroFonte(f"credenciais do Home Assistant inválidas: {exc}") from exc


def _escolher_weather(estados: list[Any], entidade: str) -> Any:
    """A entidade pedida; se ela não existir, a primeira `weather.*`."""
    for estado in estados:
        if getattr(estado, "entity_id", "") == entidade:
            return estado
    if entidade == ENTIDADE_PADRAO:
        for estado in estados:
            if str(getattr(estado, "entity_id", "")).startswith("weather."):
                return estado
    raise ErroFonte(f"entidade '{entidade}' não existe no Home Assistant")


def buscar_ha(
    *,
    cliente: Any = None,
    entidade: str = ENTIDADE_PADRAO,
    agora: Optional[datetime] = None,
) -> dict[str, Any]:
    """Leitura atual do `weather.*` do Home Assistant → dict da tabela.

    `cliente` é injetável (basta `list_states()` devolvendo objetos com
    `entity_id`, `state` e `attributes`) — os testes cobrem sem rede.
    """
    cli = cliente if cliente is not None else _cliente_padrao()
    try:
        estados = cli.list_states()
    except Exception as exc:  # noqa: BLE001 — HAError ou rede
        raise ErroFonte(f"Home Assistant indisponível: {exc}") from exc
    if not isinstance(estados, list):
        raise ErroFonte("Home Assistant devolveu lista de estados inválida")
    estado = _escolher_weather(estados, entidade)
    bruto = str(getattr(estado, "state", "") or "")
    if bruto in ("unavailable", "unknown", ""):
        raise ErroFonte(
            f"entidade '{getattr(estado, 'entity_id', entidade)}' sem leitura"
            f" (estado '{bruto or 'vazio'}')")
    attrs = dict(getattr(estado, "attributes", {}) or {})
    temperatura = converter_temperatura(
        attrs.get("temperature"), attrs.get("temperature_unit"))
    if temperatura is None:
        raise ErroFonte(
            f"entidade '{getattr(estado, 'entity_id', entidade)}' sem"
            " temperatura")
    return {
        "ts": _ts_agora(agora),
        "sensor": str(getattr(estado, "entity_id", entidade)),
        "origem": "internet",
        "temperatura_c": temperatura,
        "umidade_pct": _float(attrs.get("humidity")),
        "vento_kmh": converter_vento(
            attrs.get("wind_speed"), attrs.get("wind_speed_unit")),
        "chuva_mm": None,
        "pressao_hpa": converter_pressao(
            attrs.get("pressure"), attrs.get("pressure_unit")),
        "codigo_tempo": None,
        "condicao": descricao_condicao(bruto),
        "fonte": PROVEDOR_HA,
    }


# ---------------------------------------------------------------------------
#  Banco de dados
# ---------------------------------------------------------------------------

def _ddl(backend: str) -> list[str]:
    """DDL idempotente da tabela (PostgreSQL em produção; SQLite no sandbox)."""
    if backend == BACKEND_POSTGRES:
        id_sql = "bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY"
        ts_sql = "timestamptz"
        agora_sql = "now()"
    else:
        id_sql = "INTEGER PRIMARY KEY AUTOINCREMENT"
        ts_sql = "TEXT"
        agora_sql = "CURRENT_TIMESTAMP"
    criar = (
        f"CREATE TABLE IF NOT EXISTS {TABELA} ("
        f"id {id_sql}, "
        f"ts {ts_sql} NOT NULL, "
        "sensor text NOT NULL, "
        "origem text NOT NULL CHECK (origem IN ('internet', 'esp')), "
        "temperatura_c real, "
        "umidade_pct real, "
        "vento_kmh real, "
        "chuva_mm real, "
        "pressao_hpa real, "
        "codigo_tempo smallint, "
        "condicao text, "
        "fonte text, "
        f"criado_em {ts_sql} NOT NULL DEFAULT {agora_sql}, "
        "UNIQUE (sensor, ts)"
        ")"
    )
    indice = (
        f"CREATE INDEX IF NOT EXISTS {TABELA}_ts_idx ON {TABELA} (ts)"
    )
    return [criar, indice]


def garantir_tabela(db: Any) -> None:
    """Cria a tabela e o índice se ainda não existirem (idempotente)."""
    for sql in _ddl(getattr(db, "backend", "sqlite")):
        db.execute(sql)


def inserir_leitura(db: Any, leitura: dict[str, Any]) -> bool:
    """Grava uma leitura; devolve False se já existir (mesmo sensor e ts)."""
    marcadores = ", ".join("?" for _ in COLUNAS)
    sql = (
        f"INSERT INTO {TABELA} ({', '.join(COLUNAS)}) "
        f"VALUES ({marcadores}) "
        "ON CONFLICT (sensor, ts) DO NOTHING"
    )
    return db.execute(sql, tuple(leitura.get(c) for c in COLUNAS)) > 0


def ultima_leitura(db: Any, sensor: str) -> Optional[dict[str, Any]]:
    """Última leitura gravada do sensor (ou None se ainda não há linha)."""
    garantir_tabela(db)
    rows = db.query(
        f"SELECT {', '.join(COLUNAS_API)} FROM {TABELA} "
        "WHERE sensor = ? ORDER BY ts DESC, id DESC LIMIT 1",
        (str(sensor),),
    )
    return rows[0] if rows else None


def leitura_mudou(
    nova: dict[str, Any], anterior: Optional[dict[str, Any]]
) -> bool:
    """True se a leitura nova difere da última gravada (ou se não há última)."""
    if anterior is None:
        return True
    for campo in CAMPOS_MEDIDOS:
        v_novo = nova.get(campo)
        v_antigo = anterior.get(campo)
        if v_novo is None and v_antigo is None:
            continue
        if v_novo is None or v_antigo is None:
            return True
        if isinstance(v_novo, (int, float)) and isinstance(v_antigo, (int, float)):
            if abs(float(v_novo) - float(v_antigo)) > 1e-6:
                return True
        elif str(v_novo) != str(v_antigo):
            return True
    return False


def registrar_leitura_esp(
    db: Any,
    sensor: str,
    *,
    temperatura_c: Optional[float] = None,
    umidade_pct: Optional[float] = None,
    vento_kmh: Optional[float] = None,
    chuva_mm: Optional[float] = None,
    pressao_hpa: Optional[float] = None,
    ts: Optional[str] = None,
) -> bool:
    """Ponto de entrada dos FUTUROS sensores ESP (origem='esp').

    Mesma tabela da coleta da internet; `sensor` identifica o aparelho
    (ex.: 'esp32-01'), `ts` ISO com fuso (default: agora em UTC). Grava
    só quando há pelo menos uma medida — leitura vazia é erro, não linha.
    """
    nome = str(sensor or "").strip()
    if not nome:
        raise ValueError("sensor obrigatório")
    medidas = (temperatura_c, umidade_pct, vento_kmh, chuva_mm, pressao_hpa)
    if all(m is None for m in medidas):
        raise ValueError("informe pelo menos uma medida")
    garantir_tabela(db)
    leitura = {
        "ts": ts or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sensor": nome,
        "origem": "esp",
        "temperatura_c": temperatura_c,
        "umidade_pct": umidade_pct,
        "vento_kmh": vento_kmh,
        "chuva_mm": chuva_mm,
        "pressao_hpa": pressao_hpa,
        "codigo_tempo": None,
        "condicao": None,
        "fonte": None,
    }
    if not leitura_mudou(leitura, ultima_leitura(db, nome)):
        return False
    return inserir_leitura(db, leitura)


def coletar(
    db: Any,
    *,
    cliente: Any = None,
    entidade: str = ENTIDADE_PADRAO,
    agora: Optional[datetime] = None,
) -> dict[str, Any]:
    """Garante a tabela, lê o weather.* do HA e grava SÓ se mudou."""
    garantir_tabela(db)
    leitura = buscar_ha(cliente=cliente, entidade=entidade, agora=agora)
    anterior = ultima_leitura(db, leitura["sensor"])
    if not leitura_mudou(leitura, anterior):
        inserida = False
        motivo = "sem_mudanca"
    else:
        inserida = inserir_leitura(db, leitura)
        motivo = None if inserida else "duplicada"
    total = int(db.scalar(f"SELECT COUNT(*) FROM {TABELA}") or 0)
    return {
        "ok": True,
        "quando": leitura["ts"],
        "leitura": leitura,
        "inserida": inserida,
        "motivo": motivo,
        "total": total,
    }


def _serializar_leitura(linha: dict[str, Any]) -> dict[str, Any]:
    """Datas do Postgres → ISO (o front/JSON trabalha com texto)."""
    saida = dict(linha)
    for campo in ("ts", "criado_em"):
        valor = saida.get(campo)
        if hasattr(valor, "isoformat"):
            saida[campo] = valor.isoformat()
    return saida


def listar_leituras(
    db: Any, *, limite: int = 500, sensor: Optional[str] = None
) -> list[dict[str, Any]]:
    """Leituras gravadas em ordem cronológica (para a página/API)."""
    garantir_tabela(db)
    limite = max(1, min(int(limite), 5000))
    if sensor:
        sql = (
            f"SELECT {', '.join(COLUNAS_API)} FROM {TABELA} "
            "WHERE sensor = ? ORDER BY ts DESC, id DESC LIMIT ?"
        )
        params: tuple[Any, ...] = (str(sensor), limite)
    else:
        sql = (
            f"SELECT {', '.join(COLUNAS_API)} FROM {TABELA} "
            "ORDER BY ts DESC, id DESC LIMIT ?"
        )
        params = (limite,)
    rows = db.query(sql, params) or []
    return [_serializar_leitura(r) for r in reversed(rows)]


def resolver_dsn() -> str:
    """OD_DB_URL do ambiente ou do `.env` (nunca inventa valor)."""
    dsn = (os.environ.get("OD_DB_URL") or "").strip()
    if dsn:
        return dsn
    env = RAIZ / ".env"
    if env.exists():
        for linha in env.read_text(encoding="utf-8", errors="ignore").splitlines():
            if linha.startswith("OD_DB_URL="):
                valor = linha.split("=", 1)[1].strip().strip('"').strip("'")
                if valor:
                    return valor
    raise RuntimeError("OD_DB_URL ausente no ambiente e no .env")


def abrir_db(db_path: str = "") -> Database:
    """SQLite quando `--db` é dado (sandbox/teste); senão PostgreSQL do sistema."""
    if db_path:
        return Database(db_path, pool_size=1)
    return Database(dsn=resolver_dsn(), pool_size=1)


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------

def _imprimir_humano(rel: dict[str, Any]) -> None:
    leitura = rel["leitura"]
    if rel["inserida"]:
        estado = "gravada"
    elif rel.get("motivo") == "sem_mudanca":
        estado = "sem mudança (igual à última leitura)"
    else:
        estado = "já existia (mesmo sensor e hora)"
    partes = [f"Estacao ({leitura['sensor']}) {leitura['ts']}:"]
    if leitura.get("temperatura_c") is not None:
        partes.append(f"{leitura['temperatura_c']} °C")
    if leitura.get("umidade_pct") is not None:
        partes.append(f"{leitura['umidade_pct']}% UR")
    if leitura.get("vento_kmh") is not None:
        partes.append(f"vento {leitura['vento_kmh']} km/h")
    if leitura.get("pressao_hpa") is not None:
        partes.append(f"{leitura['pressao_hpa']} hPa")
    if leitura.get("condicao"):
        partes.append(str(leitura["condicao"]))
    print(" ".join(partes) + f" — {estado} em {TABELA} (total {rel['total']})")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Lê o clima do Home Assistant e grava no banco do sistema")
    ap.add_argument("--db", default="",
                    help="SQLite (sandbox/teste); default: OD_DB_URL (Postgres)")
    ap.add_argument("--json", action="store_true", help="saída de máquina")
    ap.add_argument("--entidade", default=ENTIDADE_PADRAO,
                    help="entidade weather.* do HA (default weather.forecast_casa)")
    args = ap.parse_args(argv)
    db: Optional[Database] = None
    try:
        db = abrir_db(args.db)
        rel = coletar(db, entidade=args.entidade)
    except (ErroFonte, DatabaseError, RuntimeError, OSError, ValueError) as exc:
        if args.json:
            print(json.dumps({"ok": False, "erro": str(exc)}, ensure_ascii=False))
        else:
            print(f"estacao_coletar: falhou — {exc}", file=sys.stderr)
        return 1
    finally:
        if db is not None:
            db.close()
    if args.json:
        print(json.dumps(rel, ensure_ascii=False))
    else:
        _imprimir_humano(rel)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
