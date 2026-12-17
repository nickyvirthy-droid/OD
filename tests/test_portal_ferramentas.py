"""Portário /f/<ferramenta> (fase 1 — ordem do dono, 21/10).

O Site vira portaria das 5 ferramentas que suportam subcaminho. Trava
aqui o contrato do portão: sem credencial não passa um byte de
ferramenta; registro aberto não vira passagem livre; o prefixo /f/<nome>
sai do caminho antes de chegar no backend; redirect do backend ganha o
prefixo de volta; WebSocket (notificações do Cofre) passa cru.
"""

from __future__ import annotations

import json
import re
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional

import pytest
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from storage.database import Database
from integrations.api import APIConfig, APIServer
from integrations.api.auth import UserStore
from integrations.api.server import APIHandler, ROTA_FERRAMENTAS


# ===========================================================================
# Infra de teste (espelha o test_api.py, sem seguir redirect — o portário
# DEVE devolver o 3xx ao navegador em vez de consumi-lo aqui)
# ===========================================================================

class _SemRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return None


_OPENER = urllib.request.build_opener(_SemRedirect)


def chamar(porta: int, metodo: str, caminho: str, *,
           corpo: Optional[dict] = None,
           headers: Optional[dict[str, str]] = None):
    """(status, bytes, headers) contra 127.0.0.1:porta, sem seguir 3xx."""
    url = f"http://127.0.0.1:{porta}{caminho}"
    dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
    req = urllib.request.Request(url, data=dados, method=metodo)
    for chave, valor in (headers or {}).items():
        req.add_header(chave, valor)
    if dados is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with _OPENER.open(req, timeout=10) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers)


class _FerramentaStub(BaseHTTPRequestHandler):
    """Backend fake: ecoa o que o proxy repassa (caminho, método, corpo)."""

    ultimo: dict[str, Any] = {}

    def log_message(self, *args) -> None:  # noqa: ANN002
        pass

    def do_GET(self) -> None:
        self._responde()

    def do_POST(self) -> None:
        self._responde()

    def _responde(self) -> None:
        tamanho = int(self.headers.get("Content-Length") or 0)
        corpo = self.rfile.read(tamanho) if tamanho else b""
        _FerramentaStub.ultimo = {
            "metodo": self.command, "path": self.path,
            "corpo": corpo, "host": self.headers.get("Host"),
            "upgrade": self.headers.get("Upgrade"),
            "cookie": self.headers.get("Cookie"),
        }
        if self.path == "/api/login":
            # Contrato real do FileBrowser v2 (22/10): JWT no CORPO,
            # text/plain, sem Set-Cookie.
            resposta = b"stub-jwt-caixa"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(resposta)))
            self.end_headers()
            self.wfile.write(resposta)
            return
        if self.path == "/pagina.html":
            # SPA no estilo FlatNotes/IT Tools: vive na raiz do site.
            resposta = (
                b'<!doctype html><html><head><base href="/" />'
                b'<link rel="stylesheet" href="/assets/app.css"></head>'
                b'<body><script src="/assets/app.js"></script>'
                b'<a href="/f/caixa/ja-prefixado">x</a>'
                b'<a href="//cdn.example.com/p">y</a></body></html>'
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(resposta)))
            self.end_headers()
            self.wfile.write(resposta)
            return
        if self.path == "/redireciona":
            self.send_response(302)
            self.send_header("Location", "/login")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/cookie":
            resposta = b"cookie-tool"
            self.send_response(200)
            self.send_header("Set-Cookie", "sessao_tool=abc123; Path=/")
            self.send_header("Content-Length", str(len(resposta)))
            self.end_headers()
            self.wfile.write(resposta)
            return
        resposta = json.dumps(
            {"metodo": self.command, "path": self.path,
             "corpo": corpo.decode("utf-8", "replace")},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resposta)))
        self.end_headers()
        self.wfile.write(resposta)


def _ws_eco(porta: list[int], registro: dict, pronto: threading.Event) -> None:
    """Servidor cru: handshake 101 fixo + eco de bytes (prova do relé)."""
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    porta.append(srv.getsockname()[1])
    pronto.set()
    conn, _ = srv.accept()
    try:
        pedidos = b""
        while b"\r\n\r\n" not in pedidos:
            pedidos += conn.recv(4096)
        registro["pedido"] = pedidos
        conn.sendall(
            b"HTTP/1.1 101 Switching Protocols\r\n"
            b"Connection: Upgrade\r\nUpgrade: websocket\r\n"
            b"Sec-WebSocket-Accept: prova\r\n\r\n"
        )
        while True:
            bloco = conn.recv(65536)
            if not bloco:
                break
            conn.sendall(bloco)
    finally:
        conn.close()
        srv.close()


@pytest.fixture
def ferramenta_stub():
    """Backend fake numa porta efêmera — o mapa do portário aponta p/ ele."""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _FerramentaStub)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_port
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def serve():
    """Sobe APIServers de teste e derruba no fim (formato do test_api)."""
    servidores: list[APIServer] = []

    def _start(config: APIConfig) -> APIServer:
        srv = APIServer(None, config=config)
        srv.serve_background()
        servidores.append(srv)
        return srv

    yield _start
    for srv in servidores:
        try:
            srv.stop()
        except Exception:  # pragma: sem cobertura — teardown defensivo
            pass


def _cfg(store=None, api_key: str = "") -> APIConfig:
    return APIConfig(
        port=0, rate_limit_max=0, user_store=store, api_key=api_key,
        owner_username="dono",
    )


def _loja(tmp_path) -> UserStore:
    store = UserStore(Database(tmp_path / "portal.db"))
    store.register("comum", "comum@example.com", "senha-comum-123")
    store.register("dono", "dono@example.com", "senha-dono-123")
    return store


def _token(srv, usuario: str) -> str:
    status, corpo, _ = chamar(
        srv.bound_port, "POST", "/auth/login",
        corpo={"username": usuario, "password": f"senha-{usuario}-123"},
    )
    assert status == 200, corpo
    return json.loads(corpo)["token"]


def _cabeca(token: str) -> dict[str, str]:
    return {"Cookie": f"od_sessao={token}"}


# ===========================================================================
# O portão
# ===========================================================================

class TestPortaoDoPortario:
    """Quem não é o dono não vê ferramenta nenhuma."""

    def test_sem_credencial_vai_para_o_login(self, serve, tmp_path) -> None:
        """Navegador sem sessão vai para o formulário DE VERDADE (/chat).

        Achado em produção (22/10): o alvo antigo /auth/login é rota de
        API (só POST) e o navegador parava num 405 sem como digitar. O
        ?next devolve o dono à ferramenta pedida após o login.
        """
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, cab = chamar(srv.bound_port, "GET", "/f/caderno/")
        assert status == 302
        assert cab["Location"] == "/chat?next=/f/caderno/"
        assert corpo == b""

    def test_chat_tem_formulario_e_guarda_do_next(self, serve, tmp_path) -> None:
        """A página de login tem o formulário e o retorno só aceita /f/.

        Trava o contrato que o dono usou em produção: sem isto ele parava
        na tela sem campo para digitar, e depois de logado não voltava
        para a ferramenta.
        """
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(srv.bound_port, "GET", "/chat")
        assert status == 200
        pagina = corpo.decode("utf-8", "replace")
        assert 'id="login-pass"' in pagina              # o campo de senha
        assert 'startsWith("/f/")' in pagina            # volta só p/ portário
        assert "/auth/session-cookie" in pagina         # cura sessão→cookie

    def test_session_cookie_converte_sessao_em_cookie(
            self, serve, tmp_path) -> None:
        """Sessão do chat (Bearer) vira cookie od_sessao — cura sessão antiga.

        Reclamação do dono (22/10): logado no chat, o /f/... pedia login
        de novo — o token antigo vivia só no localStorage, sem cookie.
        """
        srv = serve(_cfg(_loja(tmp_path)))
        token = _token(srv, "dono")
        status, corpo, cab = chamar(
            srv.bound_port, "POST", "/auth/session-cookie",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert status == 200 and json.loads(corpo)["ok"]
        assert cab.get("Set-Cookie", "").startswith(f"od_sessao={token}")

    def test_session_cookie_sem_credencial_401_e_sem_cookie(
            self, serve, tmp_path) -> None:
        """Token inválido não ganha cookie nenhum."""
        srv = serve(_cfg(_loja(tmp_path)))
        status, _, cab = chamar(
            srv.bound_port, "POST", "/auth/session-cookie",
            headers={"Authorization": "Bearer mentira"},
        )
        assert status == 401
        assert "Set-Cookie" not in cab

    def test_menu_lateral_tem_as_4_e_mesma_aba(self, serve, tmp_path) -> None:
        """Ordem do dono (22/10): as ferramentas no MENU, dentro do site.

        Duas reclamações travadas aqui: (1) os links tinham ido como
        botões no CORPO do admin — ele quer no MENU; (2) abriam em aba
        nova — ele quer dentro do site (mesma aba). IT Tools saiu do
        portário no mesmo dia (decisão dele: "a resposta é tirar").
        """
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(srv.bound_port, "GET", "/chat")
        assert status == 200
        pagina = corpo.decode("utf-8", "replace")
        # Desde 23/10 (dívida técnica §4) o JS do menu vive em
        # site/admin.js — fonte única — e chega por <script src> na página.
        assert '<script src="/site/admin.js"></script>' in pagina
        st, corpo_js, _ = chamar(srv.bound_port, "GET", "/site/admin.js")
        assert st == 200
        js = corpo_js.decode("utf-8", "replace")
        assert "function lateralFerramentas" in js
        assert '"/f/itools/"' not in js              # fora do portário
        for nome in ("caderno", "cyberchef", "caixa", "cofre"):
            assert f'"/f/{nome}/"' in js, f"menu sem {nome}"
        bloco = js.split("function lateralFerramentas")[1]
        bloco = bloco.split("window.odFormato")[0]
        assert 'target="_blank"' not in bloco   # mesma aba, como ele pediu

    def test_admin_sem_secao_de_botoes_no_corpo(self, serve, tmp_path) -> None:
        """A seção de cards que existiu no corpo do admin saiu (ficou no menu)."""
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(srv.bound_port, "GET", "/admin")
        assert status == 200
        assert "portário · só tua conta" not in corpo.decode("utf-8", "replace")

    def test_barra_fixa_e_botao_de_topo_nas_telas(self, serve, tmp_path) \
            -> None:
        """Pedidos do dono (22/10): nome fixo no topo + ↑ voltar ao topo.

        A barra (com o nome do usuário) gruda no topo ao rolar — nas TRÊS
        telas (chat/Painel/Admin); o botão flutuante ↑ é dos que têm
        herói (Painel/Admin) — o chat não precisa, o corpo dele não rola
        (pedido do dono, 22/10).
        """
        srv = serve(_cfg(_loja(tmp_path)))
        for pagina, nome_tela in (("/chat", "chat"), ("/dashboard", "painel"),
                                  ("/admin", "admin")):
            status, corpo, _ = chamar(srv.bound_port, "GET", pagina)
            assert status == 200, nome_tela
            texto = corpo.decode("utf-8", "replace")
            assert "position: sticky" in texto, f"barra não fixa em {nome_tela}"
        # O JS compartilhado (botão ↑ e a ordem de montagem) vive em
        # site/admin.js desde 23/10 (dívida técnica §4, fonte única).
        st, corpo_js, _ = chamar(srv.bound_port, "GET", "/site/admin.js")
        assert st == 200
        js = corpo_js.decode("utf-8", "replace")
        assert "function topoBotao" in js
        assert 'b.id = "odTopo"' in js
        # A MONTAGEM fica DEPOIS da guarda do herói: chat não monta.
        # (Ancora em lateralMontar(); — a atualizar() tem outra guarda odOla.)
        guarda = js.split("lateralMontar();")[1]
        pos_monta = guarda.index("topoBotao();")
        assert 'document.getElementById("odOla")' in guarda[:pos_monta]

    # --- Homebox pelo site (30/11) -------------------------------------
    # O inventário não entra no portário: é um SPA Nuxt de raiz e quebra
    # sob subcaminho. O atalho /homebox é o MESMO portão + um 302 para o
    # endereço da LAN (o IP fica no servidor, nunca no HTML/JS público).

    def test_homebox_sem_credencial_vai_para_o_login(
            self, serve, tmp_path) -> None:
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, cab = chamar(srv.bound_port, "GET", "/homebox")
        assert status == 302
        assert cab["Location"] == "/chat?next=/homebox"
        assert corpo == b""
        # O login DEVOLVE para o atalho (como faz com /f/*); sem isto o
        # dono caía no chat e precisava clicar de novo no menu.
        _, html, _ = chamar(srv.bound_port, "GET", "/chat")
        pagina = html.decode("utf-8", "replace")
        # (login manual e auto-login: as duas voltas)
        assert pagina.count('=== "/homebox"') == 2

    def test_homebox_conta_comum_leva_403(self, serve, tmp_path) -> None:
        """Registro aberto não vira chave do inventário."""
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(
            srv.bound_port, "GET", "/homebox",
            headers=_cabeca(_token(srv, "comum")),
        )
        assert status == 403
        assert json.loads(corpo)["error"] == "acesso_negado"

    def test_homebox_do_dono_vai_para_a_lan(self, serve, tmp_path) -> None:
        """Dono logado: 302 para o container na LAN (porta 8470)."""
        srv = serve(_cfg(_loja(tmp_path)))
        status, _, cab = chamar(
            srv.bound_port, "GET", "/homebox",
            headers={**_cabeca(_token(srv, "dono")),
                     "Host": "192.168.0.205:8000"},
        )
        assert status == 302
        assert cab["Location"] == "http://192.168.0.205:8470/"
        assert cab.get("Cache-Control") == "no-store"

    def test_homebox_respeita_o_host_de_origem_e_o_env(
            self, serve, tmp_path, monkeypatch) -> None:
        """No próprio servidor o 302 não sai da máquina; o alvo padrão é
        sobrescrevível por OD_HOMEB_LAN_URL (sem tocar no código)."""
        srv = serve(_cfg(_loja(tmp_path)))
        status, _, cab = chamar(
            srv.bound_port, "GET", "/homebox",
            headers={**_cabeca(_token(srv, "dono")),
                     "Host": "127.0.0.1:8000"},
        )
        assert status == 302
        assert cab["Location"] == "http://127.0.0.1:8470/"
        monkeypatch.setattr(APIHandler, "HOMEB_LAN_URL", "http://10.0.0.9:8470/")
        status, _, cab = chamar(
            srv.bound_port, "GET", "/homebox",
            headers={**_cabeca(_token(srv, "dono")),
                     "Host": "nicky-server.tail1b1f51.ts.net"},
        )
        assert status == 302
        assert cab["Location"] == "http://10.0.0.9:8470/"

    def test_homebox_no_menu_so_para_o_dono(self) -> None:
        """O Homebox é administrativo (16/12): sai do menu do SITE e mora
        no menu do PAINEL (site/admin.js) só para admin — como Legado,
        Curadoria, Marketplace e Admin."""
        raiz = Path(__file__).resolve().parents[1]
        js = (raiz / "site" / "od-nav.js").read_text(encoding="utf-8")
        assert "acessoHomebox" not in js
        assert "'/homebox', 'Homebox'" not in js
        adm = (raiz / "site" / "admin.js").read_text(encoding="utf-8")
        adm = adm[adm.index("function lateralAdmin()"):]
        assert 'href: "/homebox"' in adm and 'ico: "📦"' in adm
        # O IP da LAN NÃO aparece no JS público (só no servidor).
        assert "8470" not in js and "192.168.0.205" not in js

    def test_conta_comum_logada_leva_403(self, serve, tmp_path) -> None:
        """Registro é aberto, mas conta comum não vira passagem livre."""
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(
            srv.bound_port, "GET", "/f/caderno/",
            headers=_cabeca(_token(srv, "comum")),
        )
        assert status == 403
        assert json.loads(corpo)["error"] == "acesso_negado"

    def test_chave_do_servidor_tambem_passa(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """Chave de operador (sistema) administra sem cookie — mesma régua."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caderno",
                            ferramenta_stub)
        srv = serve(_cfg(_loja(tmp_path), api_key="chave-teste"))
        status, _, _ = chamar(srv.bound_port, "GET", "/f/caderno/",
                              headers={"X-API-Key": "chave-teste"})
        assert status == 200

    def test_dono_com_cookie_passa_e_prefixo_sai_do_caminho(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """Cookie do dono abre a ferramenta; o backend recebe sem o /f/<nome>."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caderno",
                            ferramenta_stub)
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(
            srv.bound_port, "GET", "/f/caderno/coisa?x=1",
            headers=_cabeca(_token(srv, "dono")),
        )
        assert status == 200
        eco = json.loads(corpo)
        assert eco["path"] == "/coisa?x=1"      # strip do prefixo + query
        assert eco["metodo"] == "GET"
        assert _FerramentaStub.ultimo["host"] == f"127.0.0.1:{ferramenta_stub}"

    def test_login_entrega_cookie_e_logout_derruba(
            self, serve, tmp_path) -> None:
        """/auth/login emite od_sessao (portário); logout derruba o cookie."""
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, cab = chamar(
            srv.bound_port, "POST", "/auth/login",
            corpo={"username": "dono", "password": "senha-dono-123"},
        )
        assert status == 200
        cookie = cab.get("Set-Cookie", "")
        assert cookie.startswith("od_sessao=")
        assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
        token = json.loads(corpo)["token"]
        status, _, cab2 = chamar(
            srv.bound_port, "POST", "/auth/logout",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert status == 200
        assert "Max-Age=0" in cab2.get("Set-Cookie", "")


# ===========================================================================
# O proxy
# ===========================================================================

class TestProxyDasFerramentas:
    """Prefixo sai na ida, volta na resposta — e nada se perde no caminho."""

    def test_sem_barra_final_redireciona_para_barra(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """/f/caderno (sem barra) redireciona: sem isso os relativos quebram."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caderno",
                            ferramenta_stub)
        srv = serve(_cfg(_loja(tmp_path)))
        status, _, cab = chamar(srv.bound_port, "GET", "/f/caderno",
                                headers=_cabeca(_token(srv, "dono")))
        assert status == 302
        assert cab["Location"] == "/f/caderno/"

    def test_post_corpo_e_query_repassados(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """Caixa e Cofre fazem POST/PUT: corpo e query chegam intactos."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caderno",
                            ferramenta_stub)
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(
            srv.bound_port, "POST", "/f/caderno/echo?pag=2",
            corpo={"arquivo": "nota.txt"},
            headers=_cabeca(_token(srv, "dono")),
        )
        assert status == 200
        eco = json.loads(corpo)
        assert eco["metodo"] == "POST"
        assert eco["path"] == "/echo?pag=2"
        assert json.loads(eco["corpo"]) == {"arquivo": "nota.txt"}

    def test_redirect_do_backend_ganha_prefixo(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """Backend manda /login (acha que vive na raiz) → /f/caderno/login."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caderno",
                            ferramenta_stub)
        srv = serve(_cfg(_loja(tmp_path)))
        status, _, cab = chamar(
            srv.bound_port, "GET", "/f/caderno/redireciona",
            headers=_cabeca(_token(srv, "dono")),
        )
        assert status == 302
        assert cab["Location"] == "/f/caderno/login"

    def test_cookie_do_backend_passa_ao_navegador(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """Login da ferramenta emite SEU cookie — não pode se perder no meio."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caderno",
                            ferramenta_stub)
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, cab = chamar(
            srv.bound_port, "GET", "/f/caderno/cookie",
            headers=_cabeca(_token(srv, "dono")),
        )
        assert status == 200 and corpo == b"cookie-tool"
        assert "sessao_tool=abc123" in cab.get("Set-Cookie", "")

    def test_cofre_manten_o_prefixo_no_backend(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """Cofre vive DENTRO do prefixo (DOMAIN com path): sem strip."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "cofre",
                            ferramenta_stub)
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(
            srv.bound_port, "GET", "/f/cofre/vault/",
            headers=_cabeca(_token(srv, "dono")),
        )
        assert status == 200
        assert json.loads(corpo)["path"] == "/f/cofre/vault/"

    def test_ferramenta_fora_do_ar_vira_502(self, serve, tmp_path,
                                            monkeypatch) -> None:
        """Backend morto não derruba o Site: 502 com o nome da ferramenta."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caderno", 1)
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(
            srv.bound_port, "GET", "/f/caderno/",
            headers=_cabeca(_token(srv, "dono")),
        )
        assert status == 502
        assert json.loads(corpo) == {"ok": False,
                                     "error": "ferramenta_indisponivel",
                                     "ferramenta": "caderno"}

    def test_websocket_do_cofre_passa_cru(self, serve, tmp_path,
                                          monkeypatch) -> None:
        """101 vira relé cru: notificações do Cofre chegam ao navegador."""
        registro: dict[str, bytes] = {}
        portas: list[int] = []
        pronto = threading.Event()
        threading.Thread(target=_ws_eco, args=(portas, registro, pronto),
                         daemon=True).start()
        assert pronto.wait(5), "stub de websocket não subiu"
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caderno", portas[0])
        srv = serve(_cfg(_loja(tmp_path)))
        token = _token(srv, "dono")
        bruto = socket.create_connection(("127.0.0.1", srv.bound_port), 5)
        bruto.settimeout(5)
        try:
            bruto.sendall(
                b"GET /f/caderno/ws HTTP/1.1\r\nHost: x\r\n"
                b"Cookie: od_sessao=" + token.encode("ascii") + b"\r\n"
                b"Upgrade: websocket\r\nConnection: Upgrade\r\n"
                b"Sec-WebSocket-Key: prova\r\n"
                b"Sec-WebSocket-Version: 13\r\n\r\n"
            )
            cabecalhos = b""
            while b"\r\n\r\n" not in cabecalhos:
                cabecalhos += bruto.recv(4096)
            assert b"101" in cabecalhos
            assert b"Upgrade: websocket" in cabecalhos
            bruto.sendall(b"ping-cru")
            assert bruto.recv(4096) == b"ping-cru"
        finally:
            bruto.close()
        # O upgrade do navegador chegou ao backend (o proxy não comeu).
        assert b"Upgrade: websocket" in registro["pedido"]


# ===========================================================================
# O mapa
# ===========================================================================

class TestMapaDoPortario:
    """As 4 do portário — IT Tools saiu em 22/10; casa é casa."""

    def test_somente_as_quatro_do_portario(self) -> None:
        assert set(APIHandler.FERRAMENTAS_PORTA) == {
            "caderno", "cyberchef", "caixa", "cofre"}
        assert APIHandler.FERRAMENTAS_MANTEN_PREFIXO == {"cofre"}
        assert APIHandler.FERRAMENTAS_SEM_PORTAO == ("cofre",)
        padrao = re.compile(ROTA_FERRAMENTAS)
        for nome in ("caderno", "cyberchef", "caixa", "cofre"):
            assert padrao.fullmatch(f"/f/{nome}/")
            assert padrao.fullmatch(f"/f/{nome}")
        for outra in ("livros", "kiwix", "stirling", "homebox", "itools"):
            assert padrao.fullmatch(f"/f/{outra}/") is None

    def test_ferramenta_de_casa_responde_404(self, serve, tmp_path) -> None:
        """/f/livros não existe no portário — casa é casa."""
        srv = serve(_cfg(_loja(tmp_path)))
        status, _, _ = chamar(srv.bound_port, "GET", "/f/livros/")
        assert status == 404


# ===========================================================================
# Praticidade: nenhuma senha extra (decisões do dono, 22/10)
# ===========================================================================

class TestPraticidadeSemSenha:
    """"Se for ter que digitar senha não vou querer; o objetivo é ser
    prático" — o portário é o ÚNICO gate: HTML das SPA reescrito pro
    prefixo, IT Tools fora, Cofre sem portão (clientes Bitwarden) e
    Caixa logando sozinha."""

    def test_itools_saiu_e_fica_404(self, serve, tmp_path) -> None:
        """IT Tools saiu do portário (dono, 22/10): fora do menu e da
        rota — continua em casa/tailnet na8430."""
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(srv.bound_port, "GET", "/chat")
        assert status == 200
        assert '"/f/itools/"' not in corpo.decode("utf-8", "replace")
        status, _, _ = chamar(srv.bound_port, "GET", "/f/itools/")
        assert status == 404

    def test_html_das_spa_ganha_o_prefixo(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """`<base href="/">` e `/assets/...` absoluto viram `/f/<nome>/`.

        Repro headless provou (22/10): sem isso o navegador pede os
        assets na RAIZ do site → 404 → tela branca (foi o que o dono viu
        no Caderno). `//protocolo` e `/f/...` já prefixado não se toca.
        """
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caderno",
                            ferramenta_stub)
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(
            srv.bound_port, "GET", "/f/caderno/pagina.html",
            headers=_cabeca(_token(srv, "dono")))
        assert status == 200
        texto = corpo.decode("utf-8")
        assert '<base href="/f/caderno/"' in texto
        assert 'href="/f/caderno/assets/app.css"' in texto
        assert 'src="/f/caderno/assets/app.js"' in texto
        assert 'href="/f/caixa/ja-prefixado"' in texto   # já prefixado
        assert '//cdn.example.com' in texto              # protocolo intocado

    def test_cofre_abre_sem_sessao_para_os_clientes(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """Clientes Bitwarden (app/extensão) não falam cookie od_sessao:
        o portão do cofre é a senha-mestra, mesmo modelo de instância
        pública — sem isso o celular nunca sincroniza."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "cofre",
                            ferramenta_stub)
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, _ = chamar(srv.bound_port, "GET", "/f/cofre/")
        assert status == 200                     # passa direto, sem 302
        eco = json.loads(corpo)
        assert eco["path"] == "/f/cofre/"        # prefixo mantido

    def test_cookie_duplicado_um_valido_abre(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """Navegador pode mandar DOIS od_sessao (histórico de Path/instância):
        qualquer um válido abre — um morto no meio não fecha o portão."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caderno",
                            ferramenta_stub)
        srv = serve(_cfg(_loja(tmp_path)))
        status, _, _ = chamar(
            srv.bound_port, "GET", "/f/caderno/",
            headers={"Cookie": f"od_sessao=morto-antigo; "
                               f"od_sessao={_token(srv, 'dono')}"})
        assert status == 200

    def test_caixa_loga_sozinho_e_entrega_o_cookie(
            self, serve, tmp_path, ferramenta_stub, monkeypatch) -> None:
        """Sem senha digitada: o portário loga no FileBrowser server-side
        (credencial só no .env/cofre), entrega o cookie ao navegador E já
        usa no pedido atual."""
        monkeypatch.setitem(APIHandler.FERRAMENTAS_PORTA, "caixa",
                            ferramenta_stub)
        monkeypatch.setenv("OD_FILEBROWSER_PASSWORD", "senha-caixa-teste")
        srv = serve(_cfg(_loja(tmp_path)))
        status, corpo, cab = chamar(
            srv.bound_port, "GET", "/f/caixa/pagina.html",
            headers=_cabeca(_token(srv, "dono")))
        assert status == 200
        assert "auth=stub-jwt-caixa" in cab["Set-Cookie"]   # navegador
        assert "Path=/f/caixa" in cab["Set-Cookie"]        # escopo dela
        # a SPA do FileBrowser só reconhece o JWT no localStorage:
        # o shell ganha o script que grava lá (fonte atrás do portão).
        assert 'localStorage.setItem("jwt","stub-jwt-caixa")' \
            in corpo.decode("utf-8")
        # o pedido DE FATO chegou logado no backend
        assert "auth=stub-jwt-caixa" in (
            _FerramentaStub.ultimo["cookie"] or "")
