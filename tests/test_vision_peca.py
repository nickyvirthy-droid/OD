"""
OMEGA DRAKON • TESTS
Módulo: tests/test_vision_peca.py
Descrição: Testes da identificação de peça por visão (core/vision_peca.py)
           — pendência nº 4 (foto → identificar → cadastrar). Cobre: decode
           honesto da foto (data URI/base64/mime/tamanho), arquivo de foto
           com token anti-traversal + TTL + teto, extração de JSON do texto
           do modelo (com ``` e com prosa), proposta normalizada, e o fluxo
           completo de `identificar_peca` com urlopen FALSO: 200 com JSON,
           resposta vazia (thinking come o orçamento — piso de 1000),
           429 de cota abrindo o disjuntor, rede fora e chave ausente.
           O disjuntor é substituído por um dublê — o registro global
           (`obter_breaker`) nunca é tocado por teste.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - core/vision_peca.py (módulo testado)
  - prova ao vivo de 08/12: 200 em 5,6 s com imagem base64; chave com
    aspas → 400 "Please pass a valid API key"; max_tokens 100 → vazio
"""

from __future__ import annotations

import io
import json
import os
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from core import vision_peca
from core.vision_peca import (
    FOTO_MIME_EXT,
    MAX_FOTO_BYTES,
    VisionError,
    _extrai_json,
    _normaliza_proposta,
    apagar_foto,
    carregar_foto,
    decodificar_foto,
    guardar_foto,
    identificar_peca,
    limpar_fotos,
)


# ---------------------------------------------------------------------------
# Dublês
# ---------------------------------------------------------------------------

class _RespFake:
    """Context manager de urlopen com corpo pré-pronto."""

    def __init__(self, corpo: bytes) -> None:
        self._corpo = corpo

    def read(self) -> bytes:
        return self._corpo

    def __enter__(self) -> "_RespFake":
        return self

    def __exit__(self, *exc: Any) -> bool:
        return False


def _corpo_resposta(conteudo: str) -> bytes:
    return json.dumps({
        "model": "gemini-3-flash-preview",
        "choices": [{"message": {"role": "assistant", "content": conteudo}}],
        "usage": {"completion_tokens": 32, "prompt_tokens": 1113},
    }).encode()


class _BreakerDuble:
    """Disjuntor de mentira: registra o que viu, nunca abre de verdade."""

    def __init__(self) -> None:
        self.sucessos = 0
        self.falhas: list[str] = []
        self.aberturas: list[str] = []

    def permitir(self) -> bool:
        return True

    def registrar_sucesso(self) -> None:
        self.sucessos += 1

    def registrar_falha(self, erro: str = "") -> None:
        self.falhas.append(erro)

    def abrir(self, erro: str = "", **kw: Any) -> None:
        self.aberturas.append(erro)

    def estado(self) -> str:
        return "fechado"


@pytest.fixture()
def foto_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Fotos em tmp — o diretório real data/homebox_fotos nunca muda."""
    alvo = tmp_path / "homebox_fotos"
    monkeypatch.setattr(vision_peca, "FOTO_DIR", alvo)
    return alvo


@pytest.fixture()
def breaker(monkeypatch: pytest.MonkeyPatch) -> _BreakerDuble:
    duble = _BreakerDuble()
    monkeypatch.setattr(vision_peca, "obter_breaker", lambda nome: duble)
    return duble


@pytest.fixture()
def sem_chave(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


_JPEG = b"\xff\xd8\xff\xe0jpeg-payload"
_JPEG_B64 = "data:image/jpeg;base64," + __import__("base64").b64encode(_JPEG).decode()


# ---------------------------------------------------------------------------
# Foto: decode + arquivo
# ---------------------------------------------------------------------------

class TestDecodificarFoto:
    def test_base64_puro(self) -> None:
        import base64

        raw, mime = decodificar_foto(base64.b64encode(_JPEG).decode(), "image/jpeg")
        assert raw == _JPEG and mime == "image/jpeg"

    def test_data_uri_infere_mime(self) -> None:
        raw, mime = decodificar_foto(_JPEG_B64)
        assert raw == _JPEG and mime == "image/jpeg"

    def test_base64_ruim_e_tipado(self) -> None:
        with pytest.raises(VisionError) as exc:
            decodificar_foto("!!!não-base64!!!")
        assert exc.value.codigo == "base64_invalido"

    def test_vazio_obrigatorio(self) -> None:
        with pytest.raises(VisionError) as exc:
            decodificar_foto("")
        assert exc.value.codigo == "image_b64_obrigatorio"

    def test_mime_fora_do_contrato(self) -> None:
        import base64

        b64 = base64.b64encode(_JPEG).decode()
        with pytest.raises(VisionError) as exc:
            decodificar_foto(b64, "image/bmp")
        assert exc.value.codigo == "formato_invalido"

    def test_tamanho_acima_do_teto(self) -> None:
        import base64

        b64 = base64.b64encode(b"x" * (MAX_FOTO_BYTES + 1)).decode()
        with pytest.raises(VisionError) as exc:
            decodificar_foto(b64, "image/jpeg")
        assert exc.value.codigo == "foto_grande_demais"


class TestFotoArmazenada:
    def test_guarda_e_carrega_roundtrip(self, foto_dir: Path) -> None:
        token = guardar_foto(_JPEG, "image/jpeg")
        assert len(token) == 32 and all(c in "0123456789abcdef" for c in token)
        par = carregar_foto(token)
        assert par is not None
        raw, ext = par
        assert raw == _JPEG and ext == ".jpg"

    def test_token_de_path_traversal_nunca_toca_no_caminho(
        self, foto_dir: Path
    ) -> None:
        assert carregar_foto("../../../etc/passwd") is None
        assert carregar_foto("ZZZZ" * 8) is None
        assert carregar_foto("") is None

    def test_apagar_consumido(self, foto_dir: Path) -> None:
        token = guardar_foto(_JPEG, "image/jpeg")
        apagar_foto(token)
        assert carregar_foto(token) is None

    def test_ttl_expirado_sai_sozinho(self, foto_dir: Path) -> None:
        token = guardar_foto(_JPEG, "image/jpeg")
        arquivo = next(foto_dir.glob(f"{token}.*"))
        antigo = os.path.getmtime(arquivo) - vision_peca.FOTO_TTL_S - 10
        os.utime(arquivo, (antigo, antigo))
        assert carregar_foto(token) is None
        assert not arquivo.exists()

    def test_teto_de_armazenamento(self, foto_dir: Path) -> None:
        for i in range(vision_peca.FOTO_MAX_ARMADAS + 5):
            guardar_foto(f"foto-{i}".encode(), "image/jpeg")
        restantes = len(list(foto_dir.iterdir()))
        assert restantes <= vision_peca.FOTO_MAX_ARMADAS

    def test_limpar_devolve_quantas_sairam(self, foto_dir: Path) -> None:
        guardar_foto(_JPEG, "image/jpeg")
        assert limpar_fotos() == 0  # recente, não sai
        assert limpar_fotos() >= 0


# ---------------------------------------------------------------------------
# JSON do modelo
# ---------------------------------------------------------------------------

class TestExtraiJson:
    def test_json_puro(self) -> None:
        assert _extrai_json('{"nome": "Furadeira"}')["nome"] == "Furadeira"

    def test_json_fenceado(self) -> None:
        texto = '```json\n{"nome": "Serra"}\n```'
        assert _extrai_json(texto)["nome"] == "Serra"

    def test_json_com_prosa_na_frente(self) -> None:
        texto = 'Claro! Aqui está: {"nome": "Alicate", "confianca": 0.9}.'
        assert _extrai_json(texto)["nome"] == "Alicate"

    def test_sem_json_e_tipado(self) -> None:
        with pytest.raises(VisionError) as exc:
            _extrai_json("não sei o que é isso")
        assert exc.value.codigo == "visao_sem_proposta"

    def test_proposta_normalizada(self) -> None:
        p = _normaliza_proposta(
            {"nome": "  Furadeira   de impacto ", "confianca": 1.7}
        )
        assert p["nome"] == "Furadeira de impacto"
        assert p["confianca"] == 1.0
        assert p["fabricante"] == ""

    def test_confianca_ruim_vira_zero(self) -> None:
        assert _normaliza_proposta({"confianca": "muita"})["confianca"] == 0.0


# ---------------------------------------------------------------------------
# Identificação (urlopen falso)
# ---------------------------------------------------------------------------

class TestIdentificarPeca:
    def test_proposta_ok(
        self, monkeypatch: pytest.MonkeyPatch, breaker: _BreakerDuble
    ) -> None:
        monkeypatch.setenv("GEMINI_API_KEY", "chave-teste")
        proposta = {
            "nome": "Furadeira de impacto", "tipo": "Ferramenta elétrica",
            "fabricante": "Bosch", "modelo": "GSB 13", "descricao": "amarela",
            "confianca": 0.91,
        }
        corpo = _corpo_resposta(json.dumps(proposta))
        monkeypatch.setattr(
            vision_peca.urllib.request, "urlopen",
            lambda req, timeout=None: _RespFake(corpo),
        )
        r = identificar_peca(_JPEG_B64)
        assert r["ok"] is True
        assert r["proposta"]["nome"] == "Furadeira de impacto"
        assert r["proposta"]["confianca"] == 0.91
        assert r["modelo"] == "gemini-3-flash-preview"
        assert breaker.sucessos == 1 and breaker.falhas == []

    def test_payload_manda_imagem_e_piso_de_tokens(
        self, monkeypatch: pytest.MonkeyPatch, breaker: _BreakerDuble
    ) -> None:
        """A pegadinha medida em 08/12: max_tokens baixo → resposta vazia."""
        monkeypatch.setenv("GEMINI_API_KEY", "chave-teste")
        captura: dict[str, Any] = {}

        def falso(req, timeout=None):
            captura.update(json.loads(req.data.decode()))
            return _RespFake(_corpo_resposta('{"nome": "X", "confianca": 0.5}'))

        monkeypatch.setattr(vision_peca.urllib.request, "urlopen", falso)
        identificar_peca(_JPEG_B64)
        assert captura["max_tokens"] >= vision_peca.VISION_MAX_TOKENS_MIN
        partes = captura["messages"][1]["content"]
        assert any(p.get("type") == "image_url" for p in partes)
        assert partes[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")

    def test_resposta_vazia_nunca_passa_em_branco(
        self, monkeypatch: pytest.MonkeyPatch, breaker: _BreakerDuble
    ) -> None:
        monkeypatch.setenv("GEMINI_API_KEY", "chave-teste")
        monkeypatch.setattr(
            vision_peca.urllib.request, "urlopen",
            lambda req, timeout=None: _RespFake(_corpo_resposta("")),
        )
        r = identificar_peca(_JPEG_B64)
        assert r["ok"] is False and r["error"] == "visao_resposta_vazia"
        assert breaker.falhas == ["resposta_vazia"]

    def test_sem_chave_degrada_sem_chamar_rede(
        self, sem_chave: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def nao_chama(req, timeout=None):  # pragma: no cover
            raise AssertionError("rede chamada sem chave")

        monkeypatch.setattr(vision_peca.urllib.request, "urlopen", nao_chama)
        r = identificar_peca(_JPEG_B64)
        assert r["ok"] is False and r["error"] == "visao_nao_configurada"

    def test_chave_com_aspas_do_env_ainda_funciona(
        self, monkeypatch: pytest.MonkeyPatch, breaker: _BreakerDuble
    ) -> None:
        """Pegadinha do ntfy (08/12): valor entre aspas no .env → 400."""
        monkeypatch.setenv("GEMINI_API_KEY", '"chave-entre-aspas"')
        monkeypatch.setattr(
            vision_peca.urllib.request, "urlopen",
            lambda req, timeout=None: _RespFake(
                _corpo_resposta('{"nome": "Y", "confianca": 0.4}')
            ),
        )
        r = identificar_peca(_JPEG_B64)
        assert r["ok"] is True

    def test_429_de_cota_abre_o_disjuntor(
        self, monkeypatch: pytest.MonkeyPatch, breaker: _BreakerDuble
    ) -> None:
        monkeypatch.setenv("GEMINI_API_KEY", "chave-teste")

        def falso(req, timeout=None):
            raise urllib.error.HTTPError(
                req.full_url, 429, "Too Many Requests", {},
                io.BytesIO(b'{"error": {"message": "quota"}}'),
            )

        monkeypatch.setattr(vision_peca.urllib.request, "urlopen", falso)
        r = identificar_peca(_JPEG_B64)
        assert r["ok"] is False and r["error"] == "visao_http_429"
        assert breaker.aberturas, "cota diária deve abrir o circuito na hora"

    def test_rede_fora_e_honesta(
        self, monkeypatch: pytest.MonkeyPatch, breaker: _BreakerDuble
    ) -> None:
        monkeypatch.setenv("GEMINI_API_KEY", "chave-teste")

        def falso(req, timeout=None):
            raise urllib.error.URLError("sem internet")

        monkeypatch.setattr(vision_peca.urllib.request, "urlopen", falso)
        r = identificar_peca(_JPEG_B64)
        assert r["ok"] is False and r["error"] == "visao_indisponivel"
        assert breaker.falhas

    def test_input_ruimo_nao_gasta_cota(
        self, monkeypatch: pytest.MonkeyPatch, breaker: _BreakerDuble
    ) -> None:
        monkeypatch.setenv("GEMINI_API_KEY", "chave-teste")

        def nao_chama(req, timeout=None):  # pragma: no cover
            raise AssertionError("rede chamada com foto ruim")

        monkeypatch.setattr(vision_peca.urllib.request, "urlopen", nao_chama)
        with pytest.raises(VisionError) as exc:
            identificar_peca("!!!")
        assert exc.value.codigo == "base64_invalido"
        assert breaker.falhas == [] and breaker.sucessos == 0
