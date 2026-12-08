"""
OMEGA DRAKON • CORE
Tecnologia que respira.
Módulo: core/vision_peca.py
Descrição: Identificação de PEÇA por visão — a foto (base64) vai ao Gemini
           pela porta OpenAI-compat (a mesma do core/llm.py) e volta como
           PROPOSTA estruturada (nome/tipo/fabricante/modelo/descrição/
           confiança) para o dono CONFIRMAR antes de qualquer cadastro.
           Este módulo SÓ enxerga e propõe: nada grava no Homebox (o cadastro
           é a action `homebox_criar` com confirmação de 2 passos e o anexo é
           `HomeboxClient.anexar_arquivo`). A foto bruta fica em
           data/homebox_fotos/<token> com TTL de 1 h — é ela que o token
           carrega até a confirmação chegar.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Pegadinhas medidas ao vivo (08/12, sem estas linhas o fluxo não anda):
  - chave do `.env` COM aspas → HTTP 400 "Please pass a valid API key"
    (a MESMA pegadinha do ntfy; `os.getenv().strip()` resolve);
  - `max_tokens` baixo devolve content VAZIO (completion_tokens 0): o
    thinking do Gemini 3 come o orçamento — piso medido de 1000;
  - cota free tier é 20 req/dia (docs/IAS_DISPONIVEIS.md) → 1 req por foto;
    o 429 vira erro honesto com o retryDelay, sem tentar de novo na hora.

Uso:
    from core.vision_peca import identificar_peca, guardar_foto, carregar_foto
    r = identificar_peca(b64)          # {"ok": True, "proposta": {...}}
    token = guardar_foto(raw, mime)     # token de 32 hex
    par = carregar_foto(token)          # (bytes, ext) ou None
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Optional

from core.logger import get_logger
from core.resilience import obter_breaker

__signature__ = "OD // CORE"

log = get_logger("omega.core.vision_peca")

# Mesma base/modelo da cadeia do chat (core/llm.py — regra 19): um único
# contrato OpenAI-compat significa um único jeito de autenticar e de ler
# o retryDelay da cota.
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI_MODEL_PADRAO = "gemini-3-flash-preview"
USER_AGENT = "OmegaDrakon/od-core (vision/peca)"

# Piso medido em 08/12: com max_tokens=100 a resposta veio VAZIA
# (completion_tokens 0 — thinking do Gemini 3 estoura o orçamento); com
# 1000+ responde normal em ~5,6 s. Espelho de GROQ_MAX_TOKENS_MIN.
VISION_MAX_TOKENS_MIN = 1000
DEFAULT_TEMPERATURE = 0.2  # identificação: quase determinístico, não prosa
DEFAULT_TIMEOUT_S = 60.0

# Mesmos limites do upload do registry (core/registry.py PHOTO_*):
# 6 MB de binário, mimes conhecidos.
MAX_FOTO_BYTES = 6 * 1024 * 1024
FOTO_MIME_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}

# Foto bruta: 1 h de vida (o dono confirma em segundos; TTL cobre distração)
# e teto de arquivos guardados — sem teto, cada foto abandonada é 6 MB em disco.
FOTO_DIR = Path("data/homebox_fotos")
FOTO_TTL_S = 3600.0
FOTO_MAX_ARMADAS = 20

_TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")

_PROMPT_IDENTIFICACAO = (
    "Você identifica PEÇAS, ferramentas e componentes em fotos de um acervo "
    "doméstico (oficina, casa, inventário). "
    "Responda SOMENTE com JSON válido — sem ```markdown, sem texto fora do "
    "JSON — contendo EXATAMENTE as chaves:\n"
    '  "nome": peça em português, curto (ex: "Furadeira de impacto"); '
    'se não houver peça reconhecível, string vazia;\n'
    '  "tipo": categoria (ex: "Ferramenta elétrica", "Componente eletrônico", '
    '"Ferramenta manual", "Material de construção");\n'
    '  "fabricante": marca visível na foto, ou string vazia se não houver;\n'
    '  "modelo": modelo visível, ou string vazia;\n'
    '  "descricao": UMA frase sobre o que se vê na imagem;\n'
    '  "confianca": número entre 0.0 e 1.0.\n'
    "Nunca invente marca/modelo que não estejam visíveis: vazio é honesto."
)

_CHAVES_PROPOSTA = ("nome", "tipo", "fabricante", "modelo", "descricao")


class VisionError(Exception):
    """Falha de identificação com código tipado (erro honesto no handler)."""

    def __init__(self, codigo: str, mensagem: str) -> None:
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem


# ---------------------------------------------------------------------------
# Foto bruta (o que o token carrega até a confirmação)
# ---------------------------------------------------------------------------

def decodificar_foto(image_b64: str, mime: str = "") -> tuple[bytes, str]:
    """base64 (ou data URI) → (bytes, mime resolvido).

    Raises:
        VisionError: base64 inválido, vazio, mime/tamanho fora do contrato.
    """
    bruto = str(image_b64 or "").strip()
    if not bruto:
        raise VisionError("image_b64_obrigatorio", "envie a foto em image_b64.")
    if bruto.startswith("data:"):
        # data:image/jpeg;base64,XXXX — o separador é a vírgula, não o ;
        cabecalho, _, bruto = bruto.partition(",")
        if ";" not in cabecalho or not bruto:
            raise VisionError("base64_invalido", "data URI malformada.")
        inferido = cabecalho[5:].split(";")[0].strip().lower()
        mime = mime or inferido
    try:
        raw = base64.b64decode(bruto, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise VisionError("base64_invalido", "image_b64 não é base64 válido.") from exc
    if not raw:
        raise VisionError("foto_vazia", "a foto decodificou vazia.")
    if len(raw) > MAX_FOTO_BYTES:
        raise VisionError(
            "foto_grande_demais",
            f"foto com {len(raw)} bytes (máximo {MAX_FOTO_BYTES}).",
        )
    mime = str(mime or "image/jpeg").strip().lower()
    if mime not in FOTO_MIME_EXT:
        raise VisionError(
            "formato_invalido",
            f"mime {mime!r} não suportado (jpeg/png/webp).",
        )
    return raw, mime


def guardar_foto(raw: bytes, mime: str) -> str:
    """Guarda a foto bruta e devolve o token (32 hex) do 2º passo."""
    ext = FOTO_MIME_EXT.get(str(mime or "").strip().lower())
    if ext is None:
        raise VisionError("formato_invalido", f"mime {mime!r} não suportado.")
    if not raw or len(raw) > MAX_FOTO_BYTES:
        raise VisionError("foto_grande_demais", "foto vazia ou grande demais.")
    FOTO_DIR.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    (FOTO_DIR / f"{token}{ext}").write_bytes(raw)
    # Limpeza DEPOIS de gravar: o teto é garantido na hora (a mais nova
    # fica sempre na lista dos 20 — nunca se apaga a recém-guardada).
    limpar_fotos()
    return token


def carregar_foto(token: str) -> Optional[tuple[bytes, str]]:
    """Lê a foto pelo token → (bytes, ext) ou None (token inválido/expirado).

    O token é conferido contra `^[0-9a-f]{32}$` ANTES de tocar no caminho:
    nunca concatena entrada do usuário num path (anti-traversal).
    """
    tok = str(token or "").strip().lower()
    if not _TOKEN_RE.match(tok):
        return None
    try:
        arquivos = sorted(FOTO_DIR.glob(f"{tok}.*")) if FOTO_DIR.exists() else []
    except OSError:  # pragma: no cover - disco ruim
        return None
    if not arquivos:
        return None
    arquivo = arquivos[0]
    try:
        idade = time.time() - arquivo.stat().st_mtime
        if idade > FOTO_TTL_S:
            arquivo.unlink(missing_ok=True)
            return None
        return arquivo.read_bytes(), arquivo.suffix
    except OSError:  # pragma: no cover
        return None


def apagar_foto(token: str) -> None:
    """Remove a foto após o cadastro (sucesso = não sobra dado órfão)."""
    tok = str(token or "").strip().lower()
    if not _TOKEN_RE.match(tok):
        return
    try:
        for arquivo in FOTO_DIR.glob(f"{tok}.*"):
            arquivo.unlink(missing_ok=True)
    except OSError:  # pragma: no cover
        pass


def limpar_fotos() -> int:
    """Remove fotos vencidas e o excedente de teto. Devolve quantas saíram."""
    if not FOTO_DIR.exists():
        return 0
    saiu = 0
    agora = time.time()
    try:
        arquivos = sorted(
            (f for f in FOTO_DIR.iterdir() if f.is_file()),
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )
    except OSError:  # pragma: no cover
        return 0
    for i, arquivo in enumerate(arquivos):
        try:
            vencida = (agora - arquivo.stat().st_mtime) > FOTO_TTL_S
            excedente = i >= FOTO_MAX_ARMADAS
            if vencida or excedente:
                arquivo.unlink(missing_ok=True)
                saiu += 1
        except OSError:  # pragma: no cover
            continue
    return saiu


# ---------------------------------------------------------------------------
# Identificação (Gemini pela porta OpenAI-compat)
# ---------------------------------------------------------------------------

def _extrai_json(texto: str) -> dict[str, Any]:
    """Puxa o objeto JSON da resposta mesmo vindo com ```json ou prosa.

    O modelo foi instruído a devolver só JSON, mas `` ``bordado`` `` e
    frase de abertura acontecem — extrair do primeiro ``{`` ao último ``}``
    custa 4 linhas e evita um 500 no meio do cadastro do dono.
    """
    bruto = (texto or "").strip()
    if bruto.startswith("```"):
        bruto = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", bruto).strip()
    ini, fim = bruto.find("{"), bruto.rfind("}")
    if ini == -1 or fim <= ini:
        raise VisionError(
            "visao_sem_proposta", f"resposta sem JSON ({len(bruto)} chars)."
        )
    try:
        dados = json.loads(bruto[ini : fim + 1])
    except json.JSONDecodeError as exc:
        raise VisionError(
            "visao_sem_proposta", f"JSON ilegível: {exc.msg}."
        ) from None
    if not isinstance(dados, dict):
        raise VisionError("visao_sem_proposta", "JSON não é um objeto.")
    return dados


def _normaliza_proposta(dados: dict[str, Any]) -> dict[str, Any]:
    """Campos tipados/honestos: texto colapsado, confiança em [0, 1]."""
    proposta: dict[str, Any] = {}
    for chave in _CHAVES_PROPOSTA:
        valor = dados.get(chave)
        proposta[chave] = " ".join(str(valor or "").split()) if valor is not None else ""
    try:
        conf = float(dados.get("confianca") or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    proposta["confianca"] = max(0.0, min(1.0, conf))
    return proposta


def identificar_peca(
    image_b64: str,
    mime: str = "",
    *,
    model: str = "",
    timeout: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """Enxerga a foto → proposta estruturada. NUNCA grava nada.

    Returns:
        {"ok": True, "proposta": {...}, "modelo": str, "latencia_s": float}
        ou {"ok": False, "error": codigo, "message": str} — degradação
        honesta no padrão das actions (o handler decide o status HTTP).

    Raises:
        VisionError: só para erro do INPUT (base64/mime/tamanho) — quem
        chama já sabe que a foto está ruim antes de gastar cota.
    """
    raw, mime = decodificar_foto(image_b64, mime)
    chave = os.getenv("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if not chave:
        return {
            "ok": False,
            "error": "visao_nao_configurada",
            "message": "GEMINI_API_KEY ausente no ambiente do od-core.",
        }
    breaker = obter_breaker("vision_peca")
    if not breaker.permitir():
        return {
            "ok": False,
            "error": "visao_circuito_aberto",
            "message": "Identificação em falha recente — tente de novo mais tarde.",
        }

    b64 = base64.b64encode(raw).decode("ascii")
    corpo = json.dumps(
        {
            "model": model or GEMINI_MODEL_PADRAO,
            "messages": [
                {"role": "system", "content": _PROMPT_IDENTIFICACAO},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Identifique a peça desta foto."},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{b64}"},
                        },
                    ],
                },
            ],
            "max_tokens": VISION_MAX_TOKENS_MIN,
            "temperature": DEFAULT_TEMPERATURE,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{GEMINI_BASE_URL}/chat/completions",
        data=corpo,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {chave}",
            "User-Agent": USER_AGENT,
        },
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            dados = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        detalhe = exc.read().decode("utf-8", errors="replace")[:300]
        breaker.registrar_falha(f"HTTP {exc.code}")
        if exc.code == 429:
            # Cota diária (20/dia): registra e NÃO reabre na hora — o fluxo
            # do dono recebe erro honesto em vez de esperar 20 s de retry.
            breaker.abrir(f"vision_peca HTTP 429: {detalhe}")
        log.warn("Visão: HTTP do Gemini", status=exc.code, detalhe=detalhe[:120])
        return {
            "ok": False,
            "error": f"visao_http_{exc.code}",
            "message": f"Gemini respondeu HTTP {exc.code}.",
        }
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        breaker.registrar_falha(type(exc).__name__)
        log.warn("Visão: rede falhou", erro=type(exc).__name__)
        return {
            "ok": False,
            "error": "visao_indisponivel",
            "message": f"Sem resposta do Gemini ({type(exc).__name__}).",
        }

    latencia = round(time.time() - t0, 2)
    try:
        message = (dados.get("choices") or [{}])[0].get("message") or {}
        texto = (message.get("content") or "").strip()
    except (AttributeError, IndexError, TypeError):
        texto = ""
    if not texto:
        # completion_tokens 0 = thinking comeu o orçamento (medido: piso
        # de 1000). Sem conteúdo o fluxo degrada, nunca devolve vazio.
        breaker.registrar_falha("resposta_vazia")
        return {
            "ok": False,
            "error": "visao_resposta_vazia",
            "message": "O modelo respondeu sem conteúdo.",
        }
    try:
        proposta = _normaliza_proposta(_extrai_json(texto))
    except VisionError as exc:
        breaker.registrar_falha(exc.codigo)
        return {"ok": False, "error": exc.codigo, "message": exc.mensagem}
    breaker.registrar_sucesso()
    log.info(
        "Peça identificada",
        modelo=dados.get("model", ""),
        nome=proposta["nome"] or "(sem nome)",
        confianca=proposta["confianca"],
        latencia_s=latencia,
    )
    return {
        "ok": True,
        "proposta": proposta,
        "modelo": str(dados.get("model") or ""),
        "latencia_s": latencia,
    }
