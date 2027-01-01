"""
OMEGA DRAKON • TESTS
Módulo: tests/test_meta_configurar.py
Descrição: `tools/meta_configurar.py` — fecha o nº 5 da fila (Meta/WhatsApp):
           leitura/gravação do `.env` preservando o resto, leitura dos 3
           valores no `txt.txt`, formato do app secret, máscara de segredo,
           diagnóstico do webhook (200/503/403), validação no Graph API
           (190/100) e a implantação com restart provado — tudo com
           requisição/`systemctl` injetados: **nenhuma rede e nenhum restart
           de verdade**.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projetti
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tools import meta_configurar as mc

#: App secret de teste com formato real da Meta: 32 caracteres hexadecimais.
VERDADEIRO = "0123456789abcdef0123456789abcdef"


def _http(respostas: list[tuple[str, str, tuple[int, str]]]):
    """Requisição falsa: casa por (método, prefixo da URL) — sem rede.

    `respostas` = [("GET", "http://…/health", (200, "{}")), …]
    """

    def req(url: str, headers: dict, corpo: bytes = b"", metodo: str = "GET",
            tempo: float = 20.0) -> tuple[int, str]:
        for m, prefixo, resposta in respostas:
            if m == metodo and url.startswith(prefixo):
                return resposta
        return 404, ""

    return req


# ------------------------------------------------------------------ .env
class TestEnv:
    def test_ler_env_ignora_comentarios_e_vazias(self, tmp_path: Path) -> None:
        env = tmp_path / ".env"
        env.write_text("# comentario\n\nOD_A=1\nOD_B='dois'\n", encoding="utf-8")
        assert mc.ler_env(env) == {"OD_A": "1", "OD_B": "dois"}

    def test_gravar_env_atualiza_preservando_o_resto(self, tmp_path: Path) -> None:
        env = tmp_path / ".env"
        env.write_text("OD_OUTRA=xyz\n# comentario\nOD_META_VERIFY_TOKEN=tok\n",
                       encoding="utf-8")
        tocadas = mc.gravar_env({"OD_META_TOKEN": "aa", "OD_META_PHONE_ID": "123"},
                                env)
        texto = env.read_text(encoding="utf-8")
        assert set(tocadas) == {"OD_META_TOKEN", "OD_META_PHONE_ID"}
        assert "OD_OUTRA=xyz" in texto          # outra chave intacta
        assert "# comentario" in texto          # comentário intacto
        assert "OD_META_VERIFY_TOKEN=tok" in texto
        assert "OD_META_TOKEN=aa" in texto
        assert texto.index("OD_OUTRA") < texto.index("OD_META_TOKEN")

    def test_gravar_env_modo_600(self, tmp_path: Path) -> None:
        env = tmp_path / ".env"
        env.write_text("A=1\n", encoding="utf-8")
        mc.gravar_env({"OD_META_APP_SECRET": VERDADEIRO}, env)
        assert (env.stat().st_mode & 0o777) == 0o600

    def test_ler_env_sem_arquivo_devolve_vazio(self, tmp_path: Path) -> None:
        assert mc.ler_env(tmp_path / "nao-existe") == {}


# --------------------------------------------------------------- txt.txt
class TestTextoDoDono:
    def test_acha_as_tres_chaves(self) -> None:
        texto = ("oi, ficou assim:\n"
                 "OD_META_TOKEN=tokenabc\n"
                 "OD_META_PHONE_ID=5511999999999\n"
                 "OD_META_APP_SECRET=" + VERDADEIRO + "\n"
                 "outra linha qualquer\n")
        achados = mc.segredos_do_texto(texto)
        assert achados["OD_META_TOKEN"] == "tokenabc"
        assert achados["OD_META_PHONE_ID"] == "5511999999999"
        assert achados["OD_META_APP_SECRET"] == VERDADEIRO

    def test_aceita_apelidos_e_dois_pontos(self) -> None:
        texto = "token: abc\ntelefone/phone_id=123\napp_secret: " + VERDADEIRO + "\n"
        achados = mc.segredos_do_texto(texto)
        assert achados["OD_META_TOKEN"] == "abc"
        assert achados["OD_META_PHONE_ID"] == "123"
        assert achados["OD_META_APP_SECRET"] == VERDADEIRO

    def test_linha_comum_nao_vira_segredo(self) -> None:
        texto = "migração termina em 2 dias\nOD_META_TOKEN=\n"
        assert mc.segredos_do_texto(texto) == {}


# --------------------------------------------------------------- formato
class TestFormato:
    def test_app_secret_hex_32_ok(self) -> None:
        assert mc.validar_formato({"OD_META_APP_SECRET": VERDADEIRO}) == []

    def test_app_secret_curto_reprova(self) -> None:
        erros = mc.validar_formato({"OD_META_APP_SECRET": "abc"})
        assert erros and "32 caracteres" in erros[0]

    def test_espaco_no_valor_reprova(self) -> None:
        erros = mc.validar_formato({"OD_META_TOKEN": "com espaco"})
        assert erros and "espaço" in erros[0]


class TestMascara:
    def test_nunca_devolve_o_valor_inteiro(self) -> None:
        assert VERDADEIRO not in mc.mascarar(VERDADEIRO)
        assert VERDADEIRO not in mc.mascarar("12345")
        assert "32 chars" in mc.mascarar(VERDADEIRO) or "chars" in mc.mascarar(
            VERDADEIRO)


# ------------------------------------------------------------ diagnóstico
class TestDiagnostico:
    def test_sem_credencial_post_503(self) -> None:
        env = {mc.CHAVE_VERIFY: "segredo"}
        rel = mc.diagnosticar(env, requisicao=_http([
            ("GET", "http://127.0.0.1:8000/webhook/meta?", (200, "od-diag")),
            ("POST", "http://127.0.0.1:8000/webhook/meta",
             (503, '{"error":"meta_indisponivel"}')),
        ]))
        assert rel["faltando"] == list(mc.CHAVES)
        assert rel["post"]["status"] == 503
        assert rel["verificacao"]["ok"] is True
        assert rel["pronto"] is False

    def test_com_handler_post_403(self) -> None:
        env = {mc.CHAVE_VERIFY: "segredo", "OD_META_TOKEN": "t",
               "OD_META_PHONE_ID": "1"}
        rel = mc.diagnosticar(env, requisicao=_http([
            ("GET", "http://127.0.0.1:8000/webhook/meta?", (200, "od-diag")),
            ("POST", "http://127.0.0.1:8000/webhook/meta",
             (403, '{"error":"meta_assinatura_invalida"}')),
        ]))
        assert rel["faltando"] == ["OD_META_APP_SECRET"]
        assert rel["post"]["status"] == 403
        assert "plugado" in rel["post"]["estado"]

    def test_verificacao_com_token_errado(self) -> None:
        rel = mc.diagnosticar({mc.CHAVE_VERIFY: "x"}, requisicao=_http([
            ("GET", "http://127.0.0.1:8000/webhook/meta?", (403, "")),
            ("POST", "http://127.0.0.1:8000/webhook/meta", (503, "")),
        ]))
        assert rel["verificacao"]["ok"] is False


# ------------------------------------------------------------- Graph API
class TestGraph:
    def test_200_devolve_numero_e_nome(self) -> None:
        corpo = json.dumps({"display_phone_number": "+55 11 99999-9999",
                            "verified_name": "Omega Drakon"})
        r = mc.validar_no_graph("tok", "123", requisicao=_http(
            [("GET", "https://graph.facebook.com/", (200, corpo))]))
        assert r["ok"] is True
        assert r["numero"] == "+55 11 99999-9999"

    def test_190_e_token_expirado(self) -> None:
        corpo = json.dumps({"error": {"code": 190, "message": "Invalid OAuth access token"}})
        r = mc.validar_no_graph("tok", "123", requisicao=_http(
            [("GET", "https://graph.facebook.com/", (400, corpo))]))
        assert r["ok"] is False and r["codigo"] == 190
        assert "token" in r["legenda"]

    def test_100_e_phone_id_errado(self) -> None:
        corpo = json.dumps({"error": {"code": 100, "message": "Invalid parameter"}})
        r = mc.validar_no_graph("tok", "123", requisicao=_http(
            [("GET", "https://graph.facebook.com/", (400, corpo))]))
        assert r["codigo"] == 100 and "phone_id" in r["legenda"]


# ------------------------------------------------------------ implantação
class TestAplicar:
    def _rodar(self, chamadas: list) -> object:
        def rodar(cmd, **kw):
            chamadas.append(cmd)
            if cmd[:3] == ["journalctl", "--user", "-u"]:
                return subprocess.CompletedProcess(
                    cmd, 0, "Webhook da Meta (WhatsApp) plugado\n", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return rodar

    def test_grava_restart_e_prova(self, tmp_path: Path) -> None:
        env = tmp_path / ".env"
        env.write_text("OD_META_VERIFY_TOKEN=tok\nOD_API_KEY=chave-dono\n",
                       encoding="utf-8")
        chamadas: list = []
        headers_vistos: list[dict] = []

        def req(url: str, headers: dict, corpo: bytes = b"",
                metodo: str = "GET", tempo: float = 20.0) -> tuple[int, str]:
            if url.endswith("/health"):
                headers_vistos.append(headers)
                return 200, "{}"
            if metodo == "POST" and url.endswith("/webhook/meta"):
                return 403, ""
            return 404, ""

        r = mc.aplicar({"OD_META_TOKEN": "t", "OD_META_PHONE_ID": "1",
                        "OD_META_APP_SECRET": VERDADEIRO},
                       mc.ler_env(env), caminho_env=env, rodar=self._rodar(chamadas),
                       dormir=lambda _s: None, requisicao=req)
        assert r["ok"] is True and r["health_200"] and r["log_plugado"]
        assert r["post_status"] == 403
        assert "motivo" not in r
        # /health no auth_all exige X-API-Key (defeito medido 01/01/2027)
        assert headers_vistos and headers_vistos[0].get("X-API-Key") == "chave-dono"
        assert set(r["gravadas"]) == set(mc.CHAVES)
        assert chamadas[0] == ["systemctl", "--user", "restart", "od-core"]
        texto = env.read_text(encoding="utf-8")
        assert "OD_META_VERIFY_TOKEN=tok" in texto
        assert VERDADEIRO in texto
        assert (env.stat().st_mode & 0o777) == 0o600

    def test_health_401_vira_motivo_claro(self, tmp_path: Path) -> None:
        env = tmp_path / ".env"
        env.write_text("OD_API_KEY=chave\n", encoding="utf-8")

        def req(url: str, headers: dict, corpo: bytes = b"",
                metodo: str = "GET", tempo: float = 20.0) -> tuple[int, str]:
            if url.endswith("/health"):
                return 401, ""
            if metodo == "POST":
                return 403, ""
            return 404, ""

        r = mc.aplicar({"OD_META_TOKEN": "t"}, {}, caminho_env=env,
                       rodar=self._rodar([]), dormir=lambda _s: None,
                       requisicao=req)
        assert r["ok"] is False and r["health_200"] is False
        assert "health não respondeu 200" in r["motivo"]

    def test_restart_falhando_nao_diz_ok(self, tmp_path: Path) -> None:
        env = tmp_path / ".env"
        env.write_text("A=1\n", encoding="utf-8")

        def rodar(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 1, "", "permissao negada")

        r = mc.aplicar({"OD_META_TOKEN": "t"}, {}, caminho_env=env, rodar=rodar,
                       dormir=lambda _s: None)
        assert r["ok"] is False and "restart falhou" in r["erro"]

    def test_sem_reiniciar_só_grava(self, tmp_path: Path) -> None:
        env = tmp_path / ".env"
        env.write_text("A=1\n", encoding="utf-8")
        r = mc.aplicar({"OD_META_TOKEN": "t"}, {}, reiniciar=False,
                       caminho_env=env)
        assert r["ok"] is True and r["reinicio"] is False
        assert "OD_META_TOKEN=t" in env.read_text(encoding="utf-8")


# ------------------------------------------------------------------- CLI
class TestCLI:
    def test_diagnostico_json_sem_segredo(self, tmp_path: Path, capsys,
                                          monkeypatch) -> None:
        monkeypatch.setattr(mc, "ENV", tmp_path / ".env")
        (tmp_path / ".env").write_text("OD_META_VERIFY_TOKEN=tok\n", encoding="utf-8")
        # Requisição falsa: o teste NÃO depende do servidor ao vivo (que
        # muda de 503 para 403 quando o nº 5 é implantado).
        monkeypatch.setattr(mc, "_requisicao_padrao", _http([
            ("GET", "http://127.0.0.1:8000/webhook/meta?", (200, "od-diag")),
            ("POST", "http://127.0.0.1:8000/webhook/meta",
             (503, '{"error":"meta_indisponivel"}')),
        ]))
        codigo = mc.main(["--json"])
        saida = capsys.readouterr().out
        assert codigo == 0
        assert "OD_META_TOKEN" in saida and "AUSENTE" in saida
        assert "meta_indisponivel" in saida

    def test_valores_do_txt_sao_mascarados_na_saida(self, tmp_path: Path, capsys,
                                                    monkeypatch) -> None:
        monkeypatch.setattr(mc, "ENV", tmp_path / ".env")
        monkeypatch.setattr(mc, "TXT", tmp_path / "txt.txt")
        monkeypatch.setattr(mc, "_requisicao_padrao", _http([
            ("GET", "http://127.0.0.1:8000/webhook/meta?", (200, "od-diag")),
            ("POST", "http://127.0.0.1:8000/webhook/meta", (503, "")),
        ]))
        (tmp_path / ".env").write_text("OD_META_VERIFY_TOKEN=tok\n", encoding="utf-8")
        segredo = VERDADEIRO
        (tmp_path / "txt.txt").write_text(
            f"OD_META_TOKEN={segredo}11\nOD_META_PHONE_ID=5511\n"
            f"OD_META_APP_SECRET={segredo}\n", encoding="utf-8")
        codigo = mc.main(["--de-txt", "--json", "--sem-rede"])
        saida = capsys.readouterr().out
        assert codigo == 0
        assert segredo not in saida                 # segredo nunca na saída
        assert "faltando_depois: []" in saida.replace("\n", "").replace(" ", "") or \
            '"faltando_depois": []' in saida
        assert "OD_META_APP_SECRET" in saida

    def test_aplicar_sem_valores_nao_reinicia(self, tmp_path: Path, capsys,
                                              monkeypatch) -> None:
        monkeypatch.setattr(mc, "ENV", tmp_path / ".env")
        (tmp_path / ".env").write_text("OD_META_VERIFY_TOKEN=tok\n", encoding="utf-8")
        monkeypatch.setattr(mc, "_requisicao_padrao", _http([
            ("GET", "http://127.0.0.1:8000/webhook/meta?", (200, "od-diag")),
            ("POST", "http://127.0.0.1:8000/webhook/meta", (503, "")),
        ]))
        monkeypatch.setattr(mc, "aplicar", lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("não deveria implantar sem valor")))
        codigo = mc.main(["--aplicar", "--json"])
        saida = capsys.readouterr().out
        assert codigo == 1
        assert '"ok": false' in saida and "nada implantado" in saida
