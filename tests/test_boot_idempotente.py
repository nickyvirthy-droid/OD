"""
Módulo: tests/test_boot_idempotente.py
Descrição: core/boot_idempotente.py — o OD volta sozinho depois de um apagão?

           Item do TODO §9 "Religar quando a energia volta" (software): o vigia
           desliga a máquina com segurança e o notifier avisa quando ela volta.
           Mas se o serviço de usuário não sobe no boot (linger desligado ou
           unidade disabled), quem avisa NÃO existe — e o silêncio parece
           normal. Este verificador transforma isso em check do /health.

           Nada aqui chama loginctl/systemctl de verdade: o executor é injetado.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti
"""

from __future__ import annotations

from typing import Optional

from core.boot_idempotente import (
    UNIDADES_ESSENCIAIS,
    ler_habilitada,
    ler_linger,
    verificar,
)


def _executor(mapa: dict[str, Optional[str]]):
    """Devolve um executor falso por chave (primeiro argumento útil)."""

    def executar(args: list[str]) -> Optional[str]:
        chave = " ".join(args)
        for prefixo, saida in mapa.items():
            if chave.startswith(prefixo):
                return saida
        return None

    return executar


class TestLinger:
    def test_yes_vira_true(self) -> None:
        assert ler_linger("Linger=yes\n") is True

    def test_no_vira_false(self) -> None:
        assert ler_linger("Linger=no\n") is False

    def test_saida_estranha_vira_none(self) -> None:
        assert ler_linger("") is None
        assert ler_linger("usuário não existe") is None
        assert ler_linger(None) is None


class TestHabilitada:
    def test_enabled_vira_true(self) -> None:
        assert ler_habilitada("enabled\n") is True
        assert ler_habilitada("static\n") is True

    def test_disabled_e_masked_vira_false(self) -> None:
        assert ler_habilitada("disabled\n") is False
        assert ler_habilitada("masked\n") is False
        assert ler_habilitada("not-found\n") is False

    def test_desconhecido_vira_none(self) -> None:
        assert ler_habilitada("???\n") is None
        assert ler_habilitada(None) is None


class TestVeredito:
    def test_tudo_no_lugar_e_ok(self) -> None:
        ex = _executor(
            {
                "loginctl show-user alex -p Linger": "Linger=yes\n",
                "systemctl --user is-enabled od-core.service": "enabled\n",
                "systemctl --user is-enabled od-llm.service": "enabled\n",
            }
        )
        dados = verificar(executar=ex, usuario="alex")
        assert dados["ok"] is True
        assert "linger=yes" in dados["detalhe"]
        assert "od-core.service=enabled" in dados["detalhe"]

    def test_linger_desligado_reprova(self) -> None:
        """O caso que dói: sem linger, ninguém sobe o serviço após o apagão."""
        ex = _executor(
            {
                "loginctl show-user alex -p Linger": "Linger=no\n",
                "systemctl --user is-enabled od-core.service": "enabled\n",
                "systemctl --user is-enabled od-llm.service": "enabled\n",
            }
        )
        dados = verificar(executar=ex, usuario="alex")
        assert dados["ok"] is False
        assert "linger desligado" in dados["detalhe"]
        assert "NÃO volta sozinho" in dados["detalhe"]

    def test_unidade_desabilitada_reprova(self) -> None:
        ex = _executor(
            {
                "loginctl show-user alex -p Linger": "Linger=yes\n",
                "systemctl --user is-enabled od-core.service": "disabled\n",
                "systemctl --user is-enabled od-llm.service": "enabled\n",
            }
        )
        dados = verificar(executar=ex, usuario="alex")
        assert dados["ok"] is False
        assert "od-core.service fora do boot" in dados["detalhe"]

    def test_leitura_impossivel_nao_reprova_por_achismo(self) -> None:
        """Sem conseguir ler, o check não inventa falha (mas também não prova)."""
        dados = verificar(executar=lambda args: None, usuario="alex")
        assert dados["ok"] is True
        assert any(i["detalhe"] == "não foi possível ler" for i in dados["itens"])

    def test_checa_as_unidades_essenciais_do_od(self) -> None:
        assert "od-core.service" in UNIDADES_ESSENCIAIS
        assert "od-llm.service" in UNIDADES_ESSENCIAIS
