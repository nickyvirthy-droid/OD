"""
OMEGA DRAKON • TESTS
Módulo: tests/test_homebox_foto.py
Descrição: Testes do fluxo foto → identificar → cadastrar (pendência nº 4,
           08/12): montagem do multipart à mão (stdlib), `anexar_arquivo`
           com transporte INJETADO contra o contrato apurado no swagger do
           container (POST /v1/entities/{id}/attachments, file+name), e a
           action `homebox_criar` com `foto_token` — 1ª chamada só CONFIRMA
           (nada de POST), a repetição idêntica cria E anexa, foto vencida
           recusa ANTES de criar, e sem token o comportamento antigo fica
           intocado. O disjuntor/fábrica/registro nunca são tocados de fora.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - integrations/homebox.py (_corpo_multipart, anexar_arquivo, _chamada)
  - tools/actions/actions.py (homebox_criar com foto_token + Padrão B)
  - /swagger/doc.json do od-homebox vivo (08/12, 67 rotas)
"""

from __future__ import annotations

import json
import urllib.parse
import uuid
from pathlib import Path
from typing import Any

import pytest

from core import vision_peca
from integrations import homebox as homebox_mod
from integrations.homebox import (
    HomeboxClient,
    HomeboxError,
    _corpo_multipart,
    _nome_arquivo_seguro,
    resetar_cliente,
)
from tools.actions import CATALOG
from tools.actions.actions import homebox_criar

ENTIDADE_ID = "e1a2b3c4-d5e6-7890-abcd-ef1234567890"
_JPEG = b"\xff\xd8\xff\xe0jpeg-payload"


# ---------------------------------------------------------------------------
# Dublês (mesmo padrão do test_homebox.py, autocontido)
# ---------------------------------------------------------------------------

def _pct(dados: dict[str, Any]) -> bytes:
    return json.dumps(dados).encode()


class _TransporteFalso:
    """Respostas roteirizadas por (MÉTODO, caminho) + registro de chamadas."""

    def __init__(self, respostas: dict[tuple[str, str], Any] | None = None) -> None:
        self._rotas = dict(respostas or {})
        self.chamadas: list[dict[str, Any]] = []

    def __call__(
        self, url, *, metodo="GET", headers=None, corpo=None, timeout_s=None
    ):
        parsed = urllib.parse.urlparse(url)
        self.chamadas.append({
            "url": url, "metodo": metodo.upper(), "caminho": parsed.path,
            "headers": headers or {}, "corpo": corpo,
        })
        chave = (metodo.upper(), parsed.path)
        if chave not in self._rotas:
            raise AssertionError(f"rota não roteirizada: {chave}")
        item = self._rotas[chave]
        if isinstance(item, BaseException):
            raise item
        return item


def _cliente(rotas: dict[tuple[str, str], Any]) -> tuple[HomeboxClient, _TransporteFalso]:
    transporte = _TransporteFalso(rotas)
    return HomeboxClient(api_key="chave-teste", transporte=transporte), transporte


def _rotas_criacao_com_foto(
    titulo: str = "Furadeira de impacto.jpg",
) -> dict[tuple[str, str], Any]:
    # Resposta do POST de anexo no formato MEDIDO ao vivo (10/12): o
    # Homebox devolve a ENTIDADE com a lista `attachments` atualizada —
    # é essa lista que prova que o vínculo existe (o 201 sozinho mente).
    return {
        ("POST", "/api/v1/entities"): (
            201, {},
            _pct({"id": ENTIDADE_ID, "name": "Furadeira de impacto",
                  "quantity": 1}),
        ),
        ("POST", f"/api/v1/entities/{ENTIDADE_ID}/attachments"): (
            201, {},
            _pct({"id": ENTIDADE_ID, "name": "Furadeira de impacto",
                  "attachments": [{"id": "anexo-1", "title": titulo,
                                   "type": "photo", "primary": True}]}),
        ),
    }


@pytest.fixture(autouse=True)
def _fabrica_limpa():
    resetar_cliente()
    yield
    resetar_cliente()


@pytest.fixture()
def foto_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "homebox_fotos"
    monkeypatch.setattr(vision_peca, "FOTO_DIR", alvo)
    return alvo


def _com_fabrica(cliente: Any, monkeypatch) -> None:
    monkeypatch.setattr(homebox_mod, "client_padrao", lambda: cliente)


# ---------------------------------------------------------------------------
# Multipart (stdlib) — o contrato do swagger virando bytes
# ---------------------------------------------------------------------------

class TestCorpoMultipart:
    def test_formato_completo(self) -> None:
        corpo, ctype = _corpo_multipart(
            {"name": "peca.jpg", "type": "image/jpeg", "primary": "true"},
            ("file", _JPEG, "peca.jpg"),
        )
        assert ctype.startswith("multipart/form-data; boundary=")
        boundary = ctype.split("boundary=", 1)[1]
        texto = corpo.decode("utf-8", errors="replace")
        assert corpo.startswith(f"--{boundary}".encode())
        # RFC: fechamento termina com CRLF depois do boundary final.
        assert corpo.endswith(f"--{boundary}--\r\n".encode())
        assert 'Content-Disposition: form-data; name="name"' in texto
        assert 'filename="peca.jpg"' in texto
        assert "Content-Type: image/jpeg" in texto or 'name="type"' in texto
        assert _JPEG in corpo

    def test_filename_com_crlf_nao_vira_header(self) -> None:
        seguro = _nome_arquivo_seguro("peca\r\ninjetada.jpg")
        assert "\r" not in seguro and "\n" not in seguro
        corpo, _ = _corpo_multipart(
            {"name": seguro}, ("file", _JPEG, seguro)
        )
        assert b"Content-Disposition: form-data; name=\"file\"; filename=\"peca" in corpo

    def test_conteudo_vazio_recusa(self) -> None:
        with pytest.raises(HomeboxError) as exc:
            _corpo_multipart({}, ("file", b"", "x.jpg"))
        assert exc.value.codigo == "homebox_parametro_invalido"


class TestChamadaBinaria:
    def test_conteudo_e_payload_mutuamente_exclusivos(self) -> None:
        cliente, _ = _cliente({})
        with pytest.raises(HomeboxError) as exc:
            cliente._chamada(
                "/x", payload={"a": 1}, conteudo=(b"corpo", "text/plain")
            )
        assert exc.value.codigo == "homebox_parametro_invalido"

    def test_json_continua_igual_sem_conteudo(self) -> None:
        cliente, transporte = _cliente({("GET", "/api/v1/status"): (200, {}, _pct({"ok": 1}))})
        cliente._chamada("/api/v1/status")
        assert transporte.chamadas[-1]["headers"]["Content-Type"] == "application/json"


# ---------------------------------------------------------------------------
# anexar_arquivo — a rota que nunca foi usada
# ---------------------------------------------------------------------------

class TestAnexarArquivo:
    def test_multipart_com_contrato_do_swagger(self) -> None:
        cliente, transporte = _cliente(
            _rotas_criacao_com_foto(titulo="Furadeira.jpg")
        )
        r = cliente.anexar_arquivo(
            ENTIDADE_ID, "Furadeira.jpg", _JPEG, mime="image/jpeg"
        )
        assert r["anexado"] is True and r["id"] == "anexo-1"
        chamada = transporte.chamadas[-1]
        assert chamada["metodo"] == "POST"
        assert chamada["caminho"] == f"/api/v1/entities/{ENTIDADE_ID}/attachments"
        ctype = chamada["headers"]["Content-Type"]
        assert ctype.startswith("multipart/form-data; boundary=")
        corpo = chamada["corpo"]
        assert b'name="file"' in corpo and b'filename="Furadeira.jpg"' in corpo
        assert b'name="primary"' in corpo and b"true" in corpo
        assert _JPEG in corpo
        # `type` é a CATEGORIA do enum (photo), NUNCA o MIME — mandar
        # "image/jpeg" passava no 201 mas o save falhava no banco e a
        # foto ficava órfã (bug medido ao vivo em 10/12).
        i = corpo.index(b'name="type"')
        assert b"\r\n\r\nphoto\r\n" in corpo[i : i + 80]
        # Bearer continua sendo a API key estática (session não vale).
        assert chamada["headers"]["Authorization"] == "Bearer chave-teste"

    def test_201_sem_vinculo_nao_minte(self) -> None:
        # O 201 do Homebox MENTE (medido 10/12): com o save falhando ele
        # devolve a entidade com `attachments` vazio — o cliente tem que
        # dizer `anexado: False` em vez de comemorar.
        cliente, _ = _cliente({
            ("POST", f"/api/v1/entities/{ENTIDADE_ID}/attachments"): (
                201, {}, _pct({"id": ENTIDADE_ID, "attachments": []}),
            ),
        })
        r = cliente.anexar_arquivo(ENTIDADE_ID, "x.jpg", _JPEG)
        assert r["anexado"] is False
        assert r["motivo"] == "vinculo_nao_confirmado"

    def test_resposta_sem_lista_de_anexos_tambem_e_honesta(self) -> None:
        cliente, _ = _cliente({
            ("POST", f"/api/v1/entities/{ENTIDADE_ID}/attachments"): (
                201, {}, _pct({"id": "anexo-1", "name": "x.jpg"}),
            ),
        })
        r = cliente.anexar_arquivo(ENTIDADE_ID, "x.jpg", _JPEG)
        assert r["anexado"] is False
        assert r["motivo"] == "resposta_sem_anexos"

    def test_id_invalido_nem_chama_rede(self) -> None:
        cliente, transporte = _cliente({})
        with pytest.raises(HomeboxError) as exc:
            cliente.anexar_arquivo("não-é-uuid", "x.jpg", _JPEG)
        assert exc.value.codigo == "homebox_parametro_invalido"
        assert transporte.chamadas == []

    def test_conteudo_vazio_recusa(self) -> None:
        cliente, transporte = _cliente({})
        with pytest.raises(HomeboxError):
            cliente.anexar_arquivo(ENTIDADE_ID, "x.jpg", b"")
        assert transporte.chamadas == []

    def test_auth_recusada_e_honesta(self) -> None:
        cliente, _ = _cliente({
            ("POST", f"/api/v1/entities/{ENTIDADE_ID}/attachments"): (
                401, {}, _pct({"error": "invalid key"}),
            ),
        })
        with pytest.raises(HomeboxError) as exc:
            cliente.anexar_arquivo(ENTIDADE_ID, "x.jpg", _JPEG)
        assert exc.value.codigo == "homebox_nao_autenticado"


# ---------------------------------------------------------------------------
# homebox_criar com foto_token — 2 passos + anexo
# ---------------------------------------------------------------------------

class TestHomeboxCriarComFoto:
    def _uid(self) -> str:
        # uid único por teste: a pendência é global (TTL 120 s) e não pode
        # vazar de um teste para o outro.
        return f"dono-foto-{uuid.uuid4().hex[:8]}"

    def test_primeira_chamada_so_confirma_nada_grava(
        self, monkeypatch: pytest.MonkeyPatch, foto_dir: Path
    ) -> None:
        cliente, transporte = _cliente(_rotas_criacao_com_foto())
        _com_fabrica(cliente, monkeypatch)
        token = vision_peca.guardar_foto(_JPEG, "image/jpeg")
        r = homebox_criar(
            nome="Furadeira de impacto", foto_token=token, user_id=self._uid()
        )
        assert r["ok"] is True and r["needs_confirmation"] is True
        assert "Furadeira de impacto" in r["hint"]
        assert transporte.chamadas == [], "1ª chamada não pode criar nada"

    def test_segunda_chamada_identica_cria_e_anexa(
        self, monkeypatch: pytest.MonkeyPatch, foto_dir: Path
    ) -> None:
        cliente, transporte = _cliente(_rotas_criacao_com_foto())
        _com_fabrica(cliente, monkeypatch)
        token = vision_peca.guardar_foto(_JPEG, "image/jpeg")
        uid = self._uid()
        kwargs = dict(nome="Furadeira de impacto", foto_token=token, user_id=uid)
        primeira = homebox_criar(**kwargs)
        assert primeira.get("needs_confirmation") is True
        segunda = homebox_criar(**kwargs)
        assert segunda["ok"] is True
        assert segunda["foto_anexada"] is True
        assert segunda["nome"] == "Furadeira de impacto"
        metodos = [(c["metodo"], c["caminho"]) for c in transporte.chamadas]
        assert ("POST", "/api/v1/entities") in metodos
        assert ("POST", f"/api/v1/entities/{ENTIDADE_ID}/attachments") in metodos
        # foto consumida após o sucesso (nada órfão)
        assert vision_peca.carregar_foto(token) is None

    def test_sem_token_o_comportamento_antigo_fica_intocado(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cliente, transporte = _cliente(_rotas_criacao_com_foto())
        _com_fabrica(cliente, monkeypatch)
        r = homebox_criar(nome="Furadeira de impacto")
        assert r["ok"] is True
        assert "needs_confirmation" not in r
        assert "foto_anexada" not in r
        assert len(transporte.chamadas) == 1  # só a criação, sem anexo

    def test_foto_vencida_recusa_antes_de_criar(
        self, monkeypatch: pytest.MonkeyPatch, foto_dir: Path
    ) -> None:
        cliente, transporte = _cliente(_rotas_criacao_com_foto())
        _com_fabrica(cliente, monkeypatch)
        r = homebox_criar(
            nome="X", foto_token=uuid.uuid4().hex, user_id=self._uid()
        )
        assert r["ok"] is False and r["error"] == "foto_ausente"
        assert transporte.chamadas == []

    def test_falha_no_anexo_nao_desfaz_a_peca(
        self, monkeypatch: pytest.MonkeyPatch, foto_dir: Path
    ) -> None:
        rotas = _rotas_criacao_com_foto()
        rotas[("POST", f"/api/v1/entities/{ENTIDADE_ID}/attachments")] = (
            500, {}, _pct({"error": "boom"}),
        )
        cliente, transporte = _cliente(rotas)
        _com_fabrica(cliente, monkeypatch)
        token = vision_peca.guardar_foto(_JPEG, "image/jpeg")
        uid = self._uid()
        kwargs = dict(nome="Furadeira de impacto", foto_token=token, user_id=uid)
        homebox_criar(**kwargs)
        r = homebox_criar(**kwargs)
        # peça criada (fato consumado) + falha da foto HONESTA no retorno
        assert r["ok"] is True
        assert r["foto_anexada"] is False
        assert r["foto_erro"] == "homebox_falhou"
        assert any(c["caminho"] == "/api/v1/entities" for c in transporte.chamadas)

    def test_falso_201_sem_vinculo_vira_foto_honesta(
        self, monkeypatch: pytest.MonkeyPatch, foto_dir: Path
    ) -> None:
        # Cenário medido ao vivo em 10/12: o Homebox devolve 201 com a
        # entidade mas SEM o vínculo (save falhou em silêncio) — a action
        # não pode comemorar `foto_anexada: True` sem prova.
        rotas = _rotas_criacao_com_foto()
        rotas[("POST", f"/api/v1/entities/{ENTIDADE_ID}/attachments")] = (
            201, {}, _pct({"id": ENTIDADE_ID, "attachments": []}),
        )
        cliente, transporte = _cliente(rotas)
        _com_fabrica(cliente, monkeypatch)
        token = vision_peca.guardar_foto(_JPEG, "image/jpeg")
        uid = self._uid()
        kwargs = dict(nome="Furadeira de impacto", foto_token=token, user_id=uid)
        homebox_criar(**kwargs)
        r = homebox_criar(**kwargs)
        assert r["ok"] is True  # peça criada é fato consumado
        assert r["foto_anexada"] is False
        assert r["foto_erro"] == "vinculo_nao_confirmado"
        assert any(c["caminho"] == "/api/v1/entities" for c in transporte.chamadas)

    def test_spec_declarada_para_o_app(self) -> None:
        por_nome = {a["name"]: a for a in CATALOG}
        criar = por_nome["homebox_criar"]["params"]["properties"]
        assert criar["foto_token"]["default"] == ""
