"""
OMEGA DRAKON • TESTS
Módulo: tests/test_multi_ia.py
Descrição: Convivência das várias IAs sobre o MESMO repositório (18/11).

           Ordem do dono: "agora temos um número muito grande de IAs
           trabalhando sobre OD. garanta que todas prossigam dentro da mesma
           linha sem destruir o que existe (...) mesmo que uma pare no meio do
           caminho por cota ou outra razão a próxima deve prosseguir".

           Garantias testadas aqui:
             1. O brief multi-IA (tools/brief_multi_ia.py) lê o estado real e
                entra no prompt de TODA CLI da cascata;
             2. Reescrita maciça de arquivo rastreado NÃO é commitada;
             3. Gate vermelho não encerra a sessão: a próxima CLI da cascata
                continua de onde a anterior parou.

Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import orquestrador as orch
from orquestrador import CliSpec, executar_sessao, montar_prompt_sessao
from tools import brief_multi_ia


def _spec(nome: str) -> CliSpec:
    return CliSpec(nome=nome, binario=nome.lower(), args_antes=("run",))


def _rodar(tmp_path: Path, **kwargs):
    kwargs.setdefault("validar", lambda: {
        "ok": True, "testes": "1 passed", "arquivos": ["x.py"], "diff": "x.py",
    })
    kwargs.setdefault("commitar", lambda titulo: {"ok": True, "commit": "abc1234"})
    kwargs.setdefault("fechar", lambda estado: None)
    kwargs.setdefault("clis", [_spec("A")])
    return executar_sessao(
        "adicione o botão de tema",
        arquivo_estado=tmp_path / "estado.json",
        arquivo_caixa=tmp_path / "caixa.json",
        **kwargs,
    )


class TestBriefMultiIA:
    def test_brief_traz_estado_real_do_repo(self) -> None:
        texto = brief_multi_ia.montar_brief()
        assert "BRIEF MULTI-IA" in texto
        assert "HEAD:" in texto and "origin/master:" in texto
        # As regras de convivência são o contrato entre as IAs.
        assert "NUNCA reescrever um arquivo inteiro" in texto
        assert "NÃO se reverte" in texto

    def test_brief_aponta_checkpoint_vigente(self) -> None:
        texto = brief_multi_ia.montar_brief()
        assert "Checkpoint vigente" in texto
        checkpoint = brief_multi_ia._checkpoint()
        assert checkpoint.get("chave")
        assert checkpoint["chave"] in texto

    def test_checkpoint_mais_recente_vence_mesmo_com_estado_medido(
        self, tmp_path, monkeypatch
    ) -> None:
        """Entrega recente usa `estado_medido`: antes o brief voltava dias."""
        import json

        import tools.brief_multi_ia as b

        arquivo = tmp_path / "session.json"
        arquivo.write_text(
            json.dumps(
                {
                    "entrega_recente": {
                        "pedido": "p",
                        "estado_medido": "retrato recente",
                        "proxima_sequencia": "item seguinte",
                        "updated_at": "2026-11-29T13:52:00-03:00",
                    },
                    "retomada_antiga": {
                        "pedido": "p",
                        "estado_encontrado": "retrato velho",
                        "updated_at": "2026-11-28T15:29:00-03:00",
                    },
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setattr(b, "SESSION_FILE", arquivo)

        checkpoint = b._checkpoint()
        assert checkpoint["chave"] == "entrega_recente"
        assert checkpoint["estado_medido"] == "retrato recente"

    def test_brief_mostra_retrato_e_proximo_item(self, tmp_path, monkeypatch) -> None:
        """`estado_medido` e `proxima_sequencia` aparecem, não campos vazios."""
        import json

        import tools.brief_multi_ia as b

        arquivo = tmp_path / "session.json"
        arquivo.write_text(
            json.dumps(
                {
                    "entrega": {
                        "pedido": "pedido XYZ",
                        "estado_medido": "RETRATO-XYZ",
                        "proxima_sequencia": "PROXIMO-XYZ",
                        "updated_at": "2026-11-29T13:52:00-03:00",
                    }
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setattr(b, "SESSION_FILE", arquivo)

        texto = b.montar_brief(incluir_prioridades=False)
        assert "Checkpoint vigente" in texto
        assert "RETRATO-XYZ" in texto
        assert "em aberto: PROXIMO-XYZ" in texto

    def test_brief_entra_no_prompt_da_sessao(self) -> None:
        prompt = montar_prompt_sessao("ideia", brief="BRIEF-UNICO-XYZ")
        assert "BRIEF-UNICO-XYZ" in prompt
        # Sem brief, o prompt continua íntegro (compatível com chamadas antigas).
        assert "BRIEF-UNICO-XYZ" not in montar_prompt_sessao("ideia")

    def test_brief_nunca_derruba_o_orquestrador(self, monkeypatch) -> None:
        """Falha na tool vira prompt sem brief — nunca sessão quebrada."""
        import tools.brief_multi_ia as b

        monkeypatch.setattr(b, "montar_brief", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
        assert orch._brief_para_cli() == ""


class TestTravaAntiDestruicao:
    def test_reescrita_maciça_e_detectada(self, tmp_path: Path) -> None:
        repo = tmp_path / "repo"
        repo.mkdir()
        alvo = repo / "grande.py"
        alvo.write_text("\n".join(f"linha {i}" for i in range(300)) + "\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base"],
            cwd=repo, check=True,
        )
        # A "IA" reescreve o arquivo por cima com 3 linhas (caso de 18/11).
        alvo.write_text("pronto\nok\nfim\n", encoding="utf-8")

        suspeitos = orch._reescritas_em_massa(repo)
        assert len(suspeitos) == 1
        assert "grande.py" in suspeitos[0] and "antes=300" in suspeitos[0]

    def test_edicao_normal_nao_dispara(self, tmp_path: Path) -> None:
        repo = tmp_path / "repo"
        repo.mkdir()
        alvo = repo / "normal.py"
        alvo.write_text("\n".join(f"linha {i}" for i in range(300)) + "\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base"],
            cwd=repo, check=True,
        )
        alvo.write_text(alvo.read_text(encoding="utf-8") + "linha nova\n", encoding="utf-8")
        assert orch._reescritas_em_massa(repo) == []

    def test_sessao_falha_sem_commitar(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setattr(orch, "_reescritas_em_massa", lambda repo=None: ["orquestrador.py: antes=1654 depois=251"])
        chamou_commit = []
        estado = _rodar(
            tmp_path,
            executar=lambda spec, prompt: "feito",
            commitar=lambda titulo: chamou_commit.append(titulo) or {"ok": True},
        )
        assert estado["status"] == "falhou"
        assert estado["motivo"] == "arquivo_reescrito_em_massa"
        assert chamou_commit == []          # nada publicado
        assert "depois=251" in estado["detalhe"]


class TestCascataAteConcluir:
    def test_gate_vermelho_passa_para_a_proxima_cli(self, tmp_path: Path) -> None:
        """Cota/erro de uma IA não encerra o serviço: a próxima conclui."""
        executadas: list[str] = []

        def executar(spec, prompt):
            executadas.append(spec.nome)
            return "feito"

        validacoes = iter([
            {"ok": False, "testes": "3 failed", "arquivos": ["x.py"], "diff": "x.py"},
            {"ok": True, "testes": "3 passed", "arquivos": ["x.py"], "diff": "x.py"},
        ])

        estado = _rodar(
            tmp_path,
            clis=[_spec("A"), _spec("B")],
            executar=executar,
            validar=lambda: next(validacoes),
        )
        assert executadas == ["A", "B"]
        assert estado["cli_usada"] == "B"
        assert estado["status"] == "concluido"
        assert estado["motivo"] == "implantado"

    def test_cli_indisponivel_nao_consome_a_vez(self, tmp_path: Path) -> None:
        """CLI sem cota devolve None (fail-fast) e a próxima assume no MESMO turno."""
        executadas: list[str] = []

        def executar(spec, prompt):
            executadas.append(spec.nome)
            return None if spec.nome == "A" else "feito"

        estado = _rodar(tmp_path, clis=[_spec("A"), _spec("B")], executar=executar)
        assert executadas == ["A", "B"]
        assert estado["status"] == "concluido"

    def test_todas_vermelhas_encerra_com_motivo(self, tmp_path: Path) -> None:
        estado = _rodar(
            tmp_path,
            clis=[_spec("A"), _spec("B")],
            executar=lambda spec, prompt: "feito",
            validar=lambda: {"ok": False, "testes": "5 failed", "arquivos": [], "diff": ""},
        )
        assert estado["status"] == "falhou"
        assert estado["motivo"] == "testes_vermelhos"

    def test_historico_da_falha_chega_na_proxima_cli(self, tmp_path: Path) -> None:
        prompts: list[str] = []

        def executar(spec, prompt):
            prompts.append(prompt)
            return "feito"

        validacoes = iter([
            {"ok": False, "testes": "test_x falhou: expect 485", "arquivos": ["x.py"], "diff": "x.py"},
            {"ok": True, "testes": "ok", "arquivos": ["x.py"], "diff": "x.py"},
        ])
        _rodar(
            tmp_path,
            clis=[_spec("A"), _spec("B")],
            executar=executar,
            validar=lambda: next(validacoes),
        )
        assert len(prompts) == 2
        assert "test_x falhou: expect 485" in prompts[1]
        assert "preserve o que já existe" in prompts[1]


class TestBriefResiliente:
    """O brief nunca pode derrubar a sessão: todo caminho de erro é vazio."""

    def test_rodar_engole_timeout(self, monkeypatch) -> None:
        def estoura(*a, **k):
            raise subprocess.TimeoutExpired(["git"], 15)

        monkeypatch.setattr(brief_multi_ia.subprocess, "run", estoura)
        assert brief_multi_ia._rodar(["git", "status"]) == ""

    def test_checkpoint_ilegivel_ou_sem_entradas(self, tmp_path, monkeypatch) -> None:
        import json

        arquivo = tmp_path / "session.json"
        monkeypatch.setattr(brief_multi_ia, "SESSION_FILE", arquivo)
        assert brief_multi_ia._checkpoint() == {}       # arquivo ainda não existe

        arquivo.write_text("{quebrado", encoding="utf-8")
        assert brief_multi_ia._checkpoint() == {}       # JSON inválido

        arquivo.write_text("[]", encoding="utf-8")
        assert brief_multi_ia._checkpoint() == {}       # não é objeto

        arquivo.write_text('{"a": 1, "b": "texto"}', encoding="utf-8")
        assert brief_multi_ia._checkpoint() == {}       # nenhum dict interno

    def test_atribuicoes_e_prioridades_sem_arquivo(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(brief_multi_ia, "ATRIBUICOES_FILE", tmp_path / "nao.md")
        monkeypatch.setattr(brief_multi_ia, "TODO_FILE", tmp_path / "nao.md")
        assert brief_multi_ia._atribuicoes() == []
        assert brief_multi_ia._prioridades() == []

    def test_brief_com_arvore_limpa_e_sem_checkpoint(self, monkeypatch) -> None:
        monkeypatch.setattr(brief_multi_ia, "_arvore_suja", lambda: [])
        monkeypatch.setattr(brief_multi_ia, "_checkpoint", lambda: {})
        monkeypatch.setattr(brief_multi_ia, "_atribuicoes", lambda n=2: [])
        monkeypatch.setattr(brief_multi_ia, "_prioridades", lambda: [])

        texto = brief_multi_ia.montar_brief()

        assert "Árvore limpa." in texto
        assert "Checkpoint vigente" not in texto
        assert "Prioridades P0/P1" not in texto

    def test_brief_trunca_no_teto(self, monkeypatch) -> None:
        monkeypatch.setattr(brief_multi_ia, "MAX_CHARS", 80)
        monkeypatch.setattr(brief_multi_ia, "_arvore_suja", lambda: [])
        monkeypatch.setattr(brief_multi_ia, "_checkpoint", lambda: {})
        monkeypatch.setattr(brief_multi_ia, "_atribuicoes", lambda n=2: [])
        monkeypatch.setattr(brief_multi_ia, "_prioridades", lambda: [])

        texto = brief_multi_ia.montar_brief()

        assert texto.endswith("…(brief truncado)")
        assert len(texto) < 200

    def test_idade_s_tolera_ausencia_e_lixo(self) -> None:
        assert brief_multi_ia._idade_s("") is None
        assert brief_multi_ia._idade_s("nao e data") is None
        assert brief_multi_ia._idade_s("2026-12-03T10:00:00-03:00") >= 0
        # Sem timezone: o código assume UTC e não estoura.
        assert brief_multi_ia._idade_s("2026-12-03T10:00:00") >= 0

    def test_painel_cai_no_mtime_sem_updated_at(self, tmp_path, monkeypatch) -> None:
        import json

        arquivo = tmp_path / "session.json"
        arquivo.write_text(json.dumps({"x": {"pedido": "p", "estado": "e"}}), encoding="utf-8")
        monkeypatch.setattr(brief_multi_ia, "SESSION_FILE", arquivo)
        monkeypatch.setattr(brief_multi_ia, "_rodar", lambda cmd: "abc1234")

        dados = brief_multi_ia.estado_para_painel()

        assert dados["ok"] is True
        assert dados["sincronizado"] is True
        assert dados["checkpoint"]["chave"] == "x"
        assert dados["checkpoint"]["idade_s"] is not None

    def test_painel_sem_session_nao_estoura(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(brief_multi_ia, "SESSION_FILE", tmp_path / "sumiu.json")
        monkeypatch.setattr(brief_multi_ia, "_rodar", lambda cmd: "")

        dados = brief_multi_ia.estado_para_painel()

        assert dados["checkpoint"]["chave"] == ""
        assert dados["sincronizado"] is False
        assert dados["checkpoint"]["idade_s"] is None

    def test_main_json_e_texto(self, monkeypatch, capsys) -> None:
        import json

        monkeypatch.setattr(brief_multi_ia, "_versao", lambda: "9.9.9")
        monkeypatch.setattr(brief_multi_ia, "_rodar", lambda cmd: "abc")
        monkeypatch.setattr(brief_multi_ia, "_arvore_suja", lambda: [" M x.py"])
        monkeypatch.setattr(brief_multi_ia, "_checkpoint", lambda: {"chave": "cp"})
        monkeypatch.setattr(brief_multi_ia, "_atribuicoes", lambda n=2: ["entrega"])
        monkeypatch.setattr(brief_multi_ia, "_prioridades", lambda: ["P0"])

        assert brief_multi_ia.main(["--json", "--com-prioridades"]) == 0
        dados = json.loads(capsys.readouterr().out)
        assert dados["versao"] == "9.9.9"
        assert dados["checkpoint"] == "cp"
        assert dados["prioridades"] == ["P0"]

        import tools.brief_multi_ia as b

        monkeypatch.setattr(b, "montar_brief", lambda: "BRIEF-TEXTO")
        assert b.main([]) == 0
        assert capsys.readouterr().out.strip() == "BRIEF-TEXTO"
