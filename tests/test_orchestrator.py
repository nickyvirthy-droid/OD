"""
OMEGA DRAKON • TESTS
Módulo: tests/test_orchestrator.py
Descrição: Testes do Orchestrator Pipeline (core/orchestrator.py) — Fase 3,
           item 3.4: as 8 etapas (rate limit → datetime → quick → cache →
           history → LLM → fallback → pós-processamento), atalhos e métricas.
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - Nicky core/orchestrator.py (pipeline de 8 etapas)
  - NICKY_LEGACY_ANALYSIS.md §4.2
  - ROADMAP_ABSORCAO.md Fase 3, item 3.4
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from core.event_bus import EventBus
from core.orchestrator import (
    DEFAULT_UNAVAILABLE_ERROR,
    DEFAULT_UNAVAILABLE_MESSAGE,
    RATE_LIMITED_MESSAGE,
    Orchestrator,
    OrchestratorConfig,
    OrchestrationResult,
    RateLimiter,
    RecordingProvider,
    StaticProvider,
    detect_datetime_question,
    build_datetime_line,
)
from memory.cache import LLMCache
from memory.history import ConversationHistory
from memory.quick_responses import QuickResponses


def _history(tmp_path: Path) -> ConversationHistory:
    return ConversationHistory(base_dir=tmp_path / "conversations")


def _cache(tmp_path: Path) -> LLMCache:
    return LLMCache(cache_dir=tmp_path / "llm_cache")


def _quick(tmp_path: Path) -> QuickResponses:
    return QuickResponses(data_dir=tmp_path / "quick", seed_defaults=False)


# ===========================================================================
# Rate Limiter
# ===========================================================================

class TestRateLimiter:
    """Janela deslizante por usuário."""

    def test_allows_until_limit(self) -> None:
        limiter = RateLimiter(max_requests=2, window_seconds=60.0)
        assert limiter.allow("u1") is True
        assert limiter.allow("u1") is True
        assert limiter.allow("u1") is False
        # usuários independentes
        assert limiter.allow("u2") is True

    def test_window_resets_after_time(self) -> None:
        ticks = iter([0.0, 1.0, 2.0, 61.0])
        limiter = RateLimiter(
            max_requests=2,
            window_seconds=60.0,
            clock=lambda: next(ticks),
        )
        assert limiter.allow("u1") is True
        assert limiter.allow("u1") is True
        assert limiter.allow("u1") is False  # t=2
        assert limiter.allow("u1") is True   # t=61 -> janela nova

    def test_remaining_and_clear(self) -> None:
        limiter = RateLimiter(max_requests=3, window_seconds=60.0)
        assert limiter.remaining("u1") == 3
        limiter.allow("u1")
        assert limiter.remaining("u1") == 2
        assert limiter.clear("u1") == 1
        assert limiter.remaining("u1") == 3


# ===========================================================================
# Datetime PT-BR (etapa 2)
# ===========================================================================

class TestDatetimeDetection:
    """Detecção de perguntas de data/hora."""

    def _now(self) -> time.struct_time:
        return time.struct_time(
            (2026, 9, 3, 14, 5, 0, 3, 246, -1)  # quinta, 3/9/2026 14:05
        )

    def test_time_question(self) -> None:
        for text in ["que horas são?", "me diz a hora agora", "HORA ATUAL"]:
            answer = detect_datetime_question(text, now=self._now())
            assert answer == "Agora são 14:05."

    def test_date_question(self) -> None:
        for text in ["que dia é hoje?", "qual a data de hoje", "data atual"]:
            answer = detect_datetime_question(text, now=self._now())
            assert answer == (
                "Hoje é quinta-feira, 3 de setembro de 2026."
            )

    def test_regular_message_not_datetime(self) -> None:
        assert detect_datetime_question("como você está?", now=self._now()) is None

    def test_build_datetime_line(self) -> None:
        line = build_datetime_line(now=self._now())
        assert "quinta-feira, 3 de setembro de 2026" in line
        assert "14:05" in line


# ===========================================================================
# Orchestrator — atalhos (sem LLM)
# ===========================================================================

@pytest.mark.asyncio
class TestOrchestratorShortCircuits:
    """Etapas que respondem sem chamar o LLM."""

    async def test_datetime_route(self, tmp_path: Path) -> None:
        provider = RecordingProvider("qwen", "nunca")
        orch = Orchestrator(
            providers=[provider],
            history=_history(tmp_path),
        )
        result = await orch.process("alex", "guardian", "que horas são?")
        assert result.route == "datetime"
        assert result.message.startswith("Agora são")
        assert result.ok
        assert provider.prompts == []  # LLM não foi chamado

    async def test_quick_response_route(self, tmp_path: Path) -> None:
        quick = _quick(tmp_path)
        quick.add("oi", "Olá! 😊")
        provider = RecordingProvider("qwen", "nunca")
        orch = Orchestrator(providers=[provider], quick=quick)
        result = await orch.process("alex", "guardian", "Oi")
        assert result.route == "quick_response"
        assert result.message == "Olá! 😊"
        assert provider.prompts == []

    async def test_cache_route(self, tmp_path: Path) -> None:
        cache = _cache(tmp_path)
        provider = RecordingProvider("qwen", "resposta cacheada")
        orch = Orchestrator(providers=[provider], cache=cache, history=_history(tmp_path))
        first = await orch.process("alex", "guardian", "qual a capital do brasil?")
        assert first.route == "llm"
        # segunda chamada idêntica vem do cache
        second = await orch.process("alex", "guardian", "qual a capital do brasil?")
        assert second.route == "cache"
        assert second.message == "resposta cacheada"
        assert second.cached
        assert len(provider.prompts) == 1  # LLM chamado apenas uma vez

    async def test_cache_scoped_by_profile(self, tmp_path: Path) -> None:
        cache = _cache(tmp_path)
        provider = RecordingProvider("qwen", "resposta")
        orch = Orchestrator(providers=[provider], cache=cache)
        await orch.process("alex", "guardian", "olá mundo")
        second = await orch.process("alex", "luma", "olá mundo")
        assert second.route == "llm"  # perfil diferente = cache diferente

    async def test_cache_scoped_by_user(self, tmp_path: Path) -> None:
        """Contas diferentes NÃO compartilham resposta de cache.

        Defeito medido em 08/12/2026: a chave do cache era prompt + perfil,
        sem o usuário — a mesma pergunta feita por duas contas devolvia a
        resposta da primeira ("onde eu moro?" de A respondia por B). Perfil
        não isola conta: `guardian` é o perfil de todo mundo.
        """
        cache = _cache(tmp_path)
        provider = RecordingProvider("qwen", "resposta")
        orch = Orchestrator(providers=[provider], cache=cache)
        first = await orch.process("maria", "guardian", "onde eu moro?")
        assert first.route == "llm"
        second = await orch.process("tiao", "guardian", "onde eu moro?")
        assert second.route == "llm", "cache vazou entre contas"
        assert len(provider.prompts) == 2  # o LLM foi consultado de novo
        # e a conta de origem continua acertando o próprio cache
        again = await orch.process("maria", "guardian", "onde eu moro?")
        assert again.route == "cache"
        assert again.message == "resposta"

    async def test_short_circuit_persiste_a_interacao_no_historico(
        self, tmp_path: Path
    ) -> None:
        """Resposta terminal sem LLM TAMBÉM entra no histórico (2026-09-24).

        Antes só a etapa 8 (LLM) gravava: quem repetia uma pergunta caía no
        cache/datetime/quick e via a conversa "sumir" do histórico — o
        usuário teste do chat web nem via as próprias mensagens.
        """
        history = _history(tmp_path)
        cache = _cache(tmp_path)
        quick = _quick(tmp_path)
        quick.add("oi", "Olá! 😊")
        provider = RecordingProvider("qwen", "resposta cacheada")
        orch = Orchestrator(
            providers=[provider], history=history, cache=cache, quick=quick
        )

        r_cache = await orch.process("alex", "guardian", "qual a capital do brasil?")
        assert r_cache.route == "llm"
        r_cache2 = await orch.process("alex", "guardian", "qual a capital do brasil?")
        assert r_cache2.route == "cache"
        r_dt = await orch.process("alex", "guardian", "que dia é hoje?")
        assert r_dt.route == "datetime"
        r_quick = await orch.process("alex", "guardian", "oi")
        assert r_quick.route == "quick_response"

        msgs = history.get_history("alex", "guardian")
        textos = [(m.role, m.content) for m in msgs]
        # 1º turno (llm) + turno da rota cache + datetime + quick
        assert len(msgs) == 8
        assert ("user", "qual a capital do brasil?") in textos
        assert ("assistant", "resposta cacheada") in textos
        assert ("user", "que dia é hoje?") in textos
        assert ("assistant", "Olá! 😊") in textos


# ===========================================================================
# Orchestrator — caminho LLM completo
# ===========================================================================

@pytest.mark.asyncio
class TestCacheNaoServeComando:
    """Bug real de 11/11: "liga a radio" veio do cache, sem abrir player.

    O grafo consulta o cache antes da classificação; uma resposta gravada
    antes ("Radio ligada com sucesso. Estado verificado.") era servida como
    se a action tivesse rodado — o dono chamou isso de "devaneio".
    Comando de ferramenta tem que executar e responder o resultado real.
    """

    async def test_comando_de_action_ignora_cache(self, tmp_path: Path) -> None:
        cache = _cache(tmp_path)
        cache.set(
            "liga a radio",
            "Radio ligada com sucesso. Estado verificado.",
            profile="guardian",
            llm_used="gemma-local",
        )
        provider = RecordingProvider("qwen", "resposta do llm")
        orch = Orchestrator(
            providers=[provider], cache=cache, history=_history(tmp_path)
        )
        result = await orch.process("alex", "guardian", "liga a radio")
        assert result.route != "cache"
        assert result.message != "Radio ligada com sucesso. Estado verificado."

    async def test_conversa_comum_continua_usando_cache(self, tmp_path: Path) -> None:
        cache = _cache(tmp_path)
        cache.set(
            "qual a capital do brasil?",
            "Brasília.",
            profile="guardian",
            user_id="alex",
            llm_used="gemma-local",
        )
        provider = RecordingProvider("qwen", "resposta do llm")
        orch = Orchestrator(
            providers=[provider], cache=cache, history=_history(tmp_path)
        )
        result = await orch.process("alex", "guardian", "qual a capital do brasil?")
        assert result.route == "cache"
        assert result.message == "Brasília."


@pytest.mark.asyncio
class TestOrchestratorAnonimo:
    """Conversa sem conta: papel "anonymous" e persist=False (nada no banco)."""

    async def test_persist_false_nao_grava_nada(self, tmp_path: Path) -> None:
        history = _history(tmp_path)
        cache = _cache(tmp_path)
        orch = Orchestrator(
            providers=[RecordingProvider("echo", reply="resposta")],
            history=history,
            cache=cache,
        )
        result = await orch.process(
            "anonimo", "guardian", "oi", role="anonymous", persist=False
        )
        assert result.route == "llm"
        assert history.get_history("anonimo", "guardian") == []
        assert cache.stats()["entries"] == 0

    async def test_anonimo_nao_usa_cache_nem_grava(self, tmp_path: Path) -> None:
        """persist=False: anônimo nem consulta o cache (evita servir resposta
        de outra conversa) e não grava histórico — nem na rota LLM."""
        history = _history(tmp_path)
        cache = _cache(tmp_path)
        provider = RecordingProvider("echo", reply="resposta")
        orch = Orchestrator(providers=[provider], history=history, cache=cache)
        await orch.process("alex", "guardian", "pergunta repetida")
        resultado = await orch.process(
            "anonimo", "guardian", "pergunta repetida",
            role="anonymous", persist=False,
        )
        assert resultado.route == "llm"  # cache pulado de propósito
        assert history.get_history("anonimo", "guardian") == []

    async def test_anonimo_rota_datetime_tambem_nao_grava(self, tmp_path: Path) -> None:
        """persist=False vale para TODAS as rotas terminais (datetime incluso)."""
        history = _history(tmp_path)
        orch = Orchestrator(
            providers=[RecordingProvider("echo", reply="ok")],
            history=history,
            config=OrchestratorConfig(inject_datetime=True),
        )
        resultado = await orch.process(
            "anonimo", "guardian", "que dia é hoje?",
            role="anonymous", persist=False,
        )
        assert resultado.route == "datetime"
        assert history.get_history("anonimo", "guardian") == []

    async def test_contexto_vem_do_cliente(self, tmp_path: Path) -> None:
        provider = RecordingProvider("echo", reply="ok")
        orch = Orchestrator(providers=[provider], history=_history(tmp_path))
        await orch.process(
            "anonimo", "guardian", "e agora?",
            role="anonymous", persist=False,
            extra_history=[
                {"role": "user", "content": "pergunta anterior"},
                {"role": "assistant", "content": "resposta anterior"},
            ],
        )
        prompt = provider.prompts[-1]
        assert "pergunta anterior" in prompt
        assert "resposta anterior" in prompt

    async def test_anonymous_nao_aciona_action(self, tmp_path: Path) -> None:
        from core.security.manager import SecurityManager
        from tools.actions import build_registry

        registry = build_registry(security=SecurityManager(mode="strict"))
        orch = Orchestrator(
            providers=[RecordingProvider("echo", reply="ok")],
            history=_history(tmp_path),
        )
        orch.set_action_registry(registry)

        anonimo = await orch.process(
            "anonimo", "guardian", "quantos processos estão rodando?",
            role="anonymous", persist=False,
        )
        assert anonimo.route != "action_intent"

        # o dono aciona o fast path de leitura normalmente
        dono = await orch.process(
            "alex", "guardian", "quantos processos estão rodando?", role="admin"
        )
        assert dono.route == "action_intent"


@pytest.mark.asyncio
class TestOrchestratorLLM:
    """Etapas 5–8: histórico, LLM, fallback e pós-processamento."""

    async def test_llm_route_and_persistence(self, tmp_path: Path) -> None:
        history = _history(tmp_path)
        cache = _cache(tmp_path)
        provider = RecordingProvider("qwen", "resposta do llm")
        orch = Orchestrator(
            providers=[provider],
            history=history,
            cache=cache,
        )
        result = await orch.process("alex", "guardian", "fale sobre o OD")
        assert result.route == "llm"
        assert result.llm_used == "qwen"
        assert result.message == "resposta do llm"

        # pós-processamento: histórico gravado com turno completo
        msgs = history.get_history("alex", "guardian")
        assert [m.role for m in msgs] == ["user", "assistant"]
        assert msgs[-1].llm_used == "qwen"

    async def test_prompt_contains_chatml_and_context(self, tmp_path: Path) -> None:
        history = _history(tmp_path)
        history.add_interaction("alex", "guardian", "pergunta antiga", "resposta antiga")
        provider = RecordingProvider("qwen", "ok")
        orch = Orchestrator(providers=[provider], history=history)
        await orch.process(
            "alex", "guardian", "pergunta nova",
            system_prompt="Você é o Nicky.",
        )
        prompt = provider.prompts[0]
        assert "<|im_start|>system" in prompt
        assert "Você é o Nicky." in prompt
        assert "pergunta antiga" in prompt and "resposta antiga" in prompt
        assert "pergunta nova" in prompt
        # datetime injetado no system context
        assert "Hoje é" in prompt

    async def test_inject_datetime_disabled(self, tmp_path: Path) -> None:
        provider = RecordingProvider("qwen", "ok")
        orch = Orchestrator(
            providers=[provider],
            history=_history(tmp_path),
            config=OrchestratorConfig(inject_datetime=False),
        )
        await orch.process("alex", "guardian", "oi")
        assert "Hoje é" not in provider.prompts[0]

    async def test_max_history_turns_limits_context(self, tmp_path: Path) -> None:
        history = _history(tmp_path)
        for i in range(4):
            history.add_interaction("alex", "guardian", f"p{i}", f"r{i}")
        provider = RecordingProvider("qwen", "ok")
        orch = Orchestrator(
            providers=[provider],
            history=history,
            config=OrchestratorConfig(max_history_turns=1),
        )
        await orch.process("alex", "guardian", "nova")
        prompt = provider.prompts[0]
        assert "p0" not in prompt and "r0" not in prompt
        assert "p1" not in prompt and "r1" not in prompt
        assert "p3" in prompt and "r3" in prompt  # último turno preservado

    async def test_async_provider_supported(self, tmp_path: Path) -> None:
        orch = Orchestrator(
            providers=[RecordingProvider("async_llm", "async ok")],
            history=_history(tmp_path),
        )
        result = await orch.process("alex", "guardian", "teste")
        assert result.route == "llm"
        assert result.message == "async ok"


# ===========================================================================
# Orchestrator — fallback (etapa 7)
# ===========================================================================

@pytest.mark.asyncio
class TestOrchestratorFallback:
    """Providers em ordem com fallback."""

    async def test_fallback_when_primary_fails(self, tmp_path: Path) -> None:
        primary = RecordingProvider("qwen", fail=True)
        backup = RecordingProvider("gemini", "resposta do fallback")
        orch = Orchestrator(
            providers=[primary, backup],
            history=_history(tmp_path),
        )
        result = await orch.process("alex", "guardian", "tarefa")
        assert result.route == "fallback"
        assert result.llm_used == "gemini"
        assert result.fallback_used is True
        assert result.message == "resposta do fallback"
        assert orch.metrics.snapshot()["fallback"] == 1

    async def test_all_providers_fail(self, tmp_path: Path) -> None:
        orch = Orchestrator(
            providers=[RecordingProvider("a", fail=True), RecordingProvider("b", fail=True)],
        )
        result = await orch.process("alex", "guardian", "tarefa")
        assert result.route == "llm_unavailable"
        assert not result.ok
        assert result.message == "Nenhum LLM disponível no momento."

    async def test_no_providers(self, tmp_path: Path) -> None:
        orch = Orchestrator()
        result = await orch.process("alex", "guardian", "tarefa")
        assert result.route == "llm_unavailable"

    async def test_unavailable_message_custom(self, tmp_path: Path) -> None:
        orch = Orchestrator(
            config=OrchestratorConfig(unavailable_message="sem LLM agora"),
        )
        result = await orch.process("alex", "guardian", "tarefa")
        assert result.message == "sem LLM agora"


# ===========================================================================
# Orchestrator — rate limit (etapa 1)
# ===========================================================================

@pytest.mark.asyncio
class TestOrchestratorRateLimit:
    """Limite de mensagens por usuário."""

    async def test_rate_limited_after_limit(self, tmp_path: Path) -> None:
        orch = Orchestrator(
            providers=[StaticProvider("qwen", "ok")],
            config=OrchestratorConfig(rate_limit_max=2),
        )
        assert (await orch.process("alex", "guardian", "m1")).route == "llm"
        assert (await orch.process("alex", "guardian", "m2")).route == "llm"
        third = await orch.process("alex", "guardian", "m3")
        assert third.route == "rate_limited"
        assert not third.ok
        # outro usuário não é afetado
        assert (await orch.process("bia", "guardian", "m1")).route == "llm"

    async def test_rate_limited_metrics(self, tmp_path: Path) -> None:
        orch = Orchestrator(
            providers=[StaticProvider("qwen", "ok")],
            config=OrchestratorConfig(rate_limit_max=1),
        )
        await orch.process("alex", "guardian", "m1")
        await orch.process("alex", "guardian", "m2")
        snap = orch.metrics.snapshot()
        assert snap["rate_limited"] == 1
        assert snap["processed"] == 2


# ===========================================================================
# Orchestrator — Event Bus
# ===========================================================================

class StreamingProvider:
    """Provider com `generate_stream` de verdade (o `process` usa `generate`).

    As duas vias rendem o mesmo texto, então os registros do pipeline podem ser
    comparados entre os transportes.
    """

    def __init__(self, chunks: list[str]) -> None:
        self.name = "stream-fake"
        self.chunks = chunks
        self.text = "".join(chunks)
        self.stream_calls = 0
        self.generate_calls = 0

    async def generate_stream(self, prompt: str, **options: Any):
        self.stream_calls += 1
        for chunk in self.chunks:
            yield chunk

    async def generate(self, prompt: str, **options: Any) -> str:
        self.generate_calls += 1
        return self.text


@pytest.mark.asyncio
class TestOrchestratorEventBus:
    """Publicação do evento orchestrator.responded."""

    async def _bus_com_eventos(self) -> tuple[EventBus, list[Any]]:
        """EventBus no ar + lista que coleta orchestrator.responded."""
        bus = EventBus()
        await bus.start()
        recebidos: list[Any] = []

        async def on_event(e: Any) -> None:
            recebidos.append(e)

        bus.subscribe_handler("orchestrator.responded", on_event)
        return bus, recebidos

    async def test_publishes_responded(self, tmp_path: Path) -> None:
        bus = EventBus()
        await bus.start()
        received: list[Any] = []

        async def on_event(e: Any) -> None:
            received.append(e)

        bus.subscribe_handler("orchestrator.responded", on_event)
        orch = Orchestrator(
            providers=[StaticProvider("qwen", "oi")],
            event_bus=bus,
        )
        result = await orch.process("alex", "guardian", "olá")
        assert len(received) == 1
        event = received[0]
        assert event.data["route"] == "llm"
        assert event.data["message"] == "oi"
        assert event.data["user_id"] == "alex"

    async def test_no_event_without_bus(self, tmp_path: Path) -> None:
        orch = Orchestrator(providers=[StaticProvider("qwen", "oi")])
        result = await orch.process("alex", "guardian", "olá")  # não deve quebrar
        assert result.route == "llm"

    async def test_stream_publica_o_mesmo_evento_do_process(self) -> None:
        """Mesma conversa, mesmo evento — REST e WebSocket não divergem."""
        bus_rest, eventos_rest = await self._bus_com_eventos()
        bus_ws, eventos_ws = await self._bus_com_eventos()
        provider_rest = StreamingProvider(["olá", " do", " REST"])
        provider_ws = StreamingProvider(["olá", " do", " REST"])
        orch_rest = Orchestrator(providers=[provider_rest], event_bus=bus_rest)
        orch_ws = Orchestrator(providers=[provider_ws], event_bus=bus_ws)

        await orch_rest.process("alex", "guardian", "oi")
        async for _ in orch_ws.process_stream("alex", "guardian", "oi"):
            pass

        assert len(eventos_rest) == 1
        assert len(eventos_ws) == 1, "o stream deve finalizar uma única vez"
        assert eventos_ws[0].data == eventos_rest[0].data
        assert eventos_ws[0].data["route"] == "llm"
        assert eventos_ws[0].data["message"] == "olá do REST"
        assert eventos_ws[0].source == "orchestrator"
        # O stream prova que streamou (não caiu no `generate`).
        assert provider_ws.stream_calls == 1
        assert provider_ws.generate_calls == 0

    async def test_stream_finaliza_atalhos_sem_llm(self) -> None:
        """datetime/quick/cache também contam e publicam (antes só o LLM)."""
        bus, eventos = await self._bus_com_eventos()
        orch = Orchestrator(
            providers=[StaticProvider("qwen", "x")],
            event_bus=bus,
            config=OrchestratorConfig(inject_datetime=True),
        )

        chunks = [
            c async for c in orch.process_stream("alex", "guardian", "que horas são?")
        ]

        assert chunks[-1]["route"] == "datetime"
        assert len(eventos) == 1
        assert eventos[0].data["route"] == "datetime"
        assert eventos[0].data["message"] == chunks[-1]["content"]
        assert orch.metrics.processed == 1
        assert orch.metrics.datetime == 1

    async def test_stream_grava_a_interacao_terminal_sem_llm(self, tmp_path: Path) -> None:
        """WS com rota terminal (datetime) registra o turno no histórico."""
        history = _history(tmp_path)
        orch = Orchestrator(
            providers=[StaticProvider("qwen", "x")],
            history=history,
            config=OrchestratorConfig(inject_datetime=True),
        )

        chunks = [
            c async for c in orch.process_stream("alex", "guardian", "que horas são?")
        ]

        assert chunks[-1]["route"] == "datetime"
        msgs = history.get_history("alex", "guardian")
        assert [m.role for m in msgs] == ["user", "assistant"]
        assert msgs[-1].content == chunks[-1]["content"]

    async def test_stream_rate_limit_publica_a_mesma_mensagem(self) -> None:
        """Cliente recebe o código curto; o evento casa com o do `process`."""
        bus, eventos = await self._bus_com_eventos()
        orch = Orchestrator(
            providers=[StaticProvider("qwen", "oi")],
            event_bus=bus,
            config=OrchestratorConfig(rate_limit_max=1, rate_window_seconds=60.0),
        )

        async for _ in orch.process_stream("alex", "guardian", "m1"):
            pass
        chunks = [c async for c in orch.process_stream("alex", "guardian", "m2")]

        assert {"type": "error", "message": "rate_limited"} in chunks
        assert len(eventos) == 2, "a mensagem limitada também é registrada"
        assert eventos[1].data["route"] == "rate_limited"
        assert eventos[1].data["message"] == RATE_LIMITED_MESSAGE
        assert orch.metrics.processed == 2
        assert orch.metrics.rate_limited == 1

    async def test_stream_sem_providers_registra_indisponivel(self) -> None:
        """Sem provider, o evento sai igual ao do `process` (llm_unavailable)."""
        bus, eventos = await self._bus_com_eventos()
        orch = Orchestrator(providers=[], event_bus=bus)

        chunks = [c async for c in orch.process_stream("alex", "guardian", "oi")]

        assert chunks[-1] == {"type": "error", "message": "providers_indisponiveis"}
        assert len(eventos) == 1
        # O evento carrega o mesmo shape do `process` (user_id, profile, route,
        # message, llm_used): o motivo do erro fica no resultado, não no evento.
        dados = eventos[0].data
        assert dados == {
            "user_id": "alex",
            "profile": "guardian",
            "route": "llm_unavailable",
            "message": DEFAULT_UNAVAILABLE_MESSAGE,
            "llm_used": "",
        }
        assert orch.metrics.processed == 1
        assert orch.metrics.unavailable == 1

    async def test_stream_sem_bus_nao_quebra(self) -> None:
        provider = StreamingProvider(["olá"])
        orch = Orchestrator(providers=[provider])

        chunks = [c async for c in orch.process_stream("alex", "guardian", "oi")]

        assert chunks[-1]["type"] == "done"
        assert chunks[-1]["content"] == "olá"
        assert orch.metrics.processed == 1

    async def test_stream_atende_provider_sync(self) -> None:
        """Provider sync responde no stream, como já respondia no REST."""
        provider = StaticProvider("qwen", "oi")
        orch = Orchestrator(providers=[provider])

        chunks = [c async for c in orch.process_stream("alex", "guardian", "olá")]
        assert chunks[-1]["type"] == "done", chunks
        assert chunks[-1]["content"] == "oi"
        assert chunks[-1]["route"] == "llm"
        assert chunks[-1]["llm_used"] == "qwen"

        result = await Orchestrator(providers=[StaticProvider("qwen", "oi")]).process(
            "alex", "guardian", "olá"
        )
        assert result.route == "llm"
        assert result.message == "oi"


# ===========================================================================
# Orchestrator — métricas e dump
# ===========================================================================

class TestOrchestratorMetrics:
    """Métricas e diagnóstico."""

    @pytest.mark.asyncio
    async def test_metrics_by_route(self, tmp_path: Path) -> None:
        quick = _quick(tmp_path)
        quick.add("oi", "olá")
        cache = _cache(tmp_path)
        orch = Orchestrator(
            providers=[RecordingProvider("qwen", "x")],
            history=_history(tmp_path),
            cache=cache,
            quick=quick,
            config=OrchestratorConfig(rate_limit_max=100),
        )
        await orch.process("alex", "guardian", "oi")                    # quick
        await orch.process("alex", "guardian", "que horas são?")        # datetime
        await orch.process("alex", "guardian", "mensagem llm")          # llm
        await orch.process("alex", "guardian", "mensagem llm")          # cache
        snap = orch.metrics.snapshot()
        assert snap["processed"] == 4
        assert snap["quick"] == 1
        assert snap["datetime"] == 1
        assert snap["llm"] == 1
        assert snap["cache_hits"] == 1
        assert snap["errors"] == 0
        assert snap["avg_latency_ms"] >= 0

    def test_dump(self) -> None:
        orch = Orchestrator(providers=[StaticProvider("qwen", "x")])
        dump = orch.dump()
        assert dump["providers"] == ["qwen"]
        assert len(dump["stages"]) == 9  # + action_intents (v0.27.5)
        # 27/12: default subiu de 10 para 30/min por usuário (o dono
        # trabalhando no chat batia em "rate_limited" com 10).
        assert dump["config"]["rate_limit_max"] == 30
        assert dump["metrics"]["processed"] == 0

    def test_add_provider(self) -> None:
        orch = Orchestrator()
        assert orch.dump()["providers"] == []
        orch.add_provider(StaticProvider("qwen", "x"))
        orch.add_provider(StaticProvider("gemini", "y"))
        assert orch.dump()["providers"] == ["qwen", "gemini"]

    def test_result_to_dict(self) -> None:
        result = OrchestrationResult(user_id="a", profile="p", text="t", route="llm", message="m")
        data = result.to_dict()
        assert data["route"] == "llm"
        assert data["ok"] is True
        assert data["message"] == "m"


# ===========================================================================
# Orchestrator — ActionRegistry integration (Fase 7.4)
# ===========================================================================

@pytest.mark.asyncio
class TestOrchestratorActionRegistry:
    """Integração do Orchestrator com ActionRegistry para execução de ações.

    O Orchestrator agora suporta execute_action() para executar ações do
    catálogo via ActionRegistry, com controle de acesso via Security Layer.
    """

    async def test_execute_action_with_registry(self, tmp_path: Path) -> None:
        from tools.registry import ActionRegistry
        from core.security import SecurityManager
        from tools.actions import build_registry

        security = SecurityManager(mode="strict")
        registry = build_registry(security=security)
        orch = Orchestrator(
            providers=[StaticProvider("test", "ok")],
            action_registry=registry,
        )
        assert orch.action_registry is not None
        assert orch.action_registry.metrics.actions == 132

    async def test_execute_action_success(self, tmp_path: Path) -> None:
        from tools.registry import ActionRegistry
        from core.security import SecurityManager
        from tools.actions import build_registry

        security = SecurityManager(mode="strict")
        registry = build_registry(security=security)
        orch = Orchestrator(
            providers=[StaticProvider("test", "ok")],
            action_registry=registry,
        )
        result = await orch.execute_action("system_info", role="admin")
        assert result is not None
        assert "system" in result
        assert "node" in result

    async def test_execute_action_datetime(self, tmp_path: Path) -> None:
        from tools.registry import ActionRegistry
        from core.security import SecurityManager
        from tools.actions import build_registry

        security = SecurityManager(mode="strict")
        registry = build_registry(security=security)
        orch = Orchestrator(
            providers=[StaticProvider("test", "ok")],
            action_registry=registry,
        )
        result = await orch.execute_action("datetime", role="admin")
        assert result is not None
        assert "date" in result
        assert "time" in result

    async def test_execute_action_with_params(self, tmp_path: Path) -> None:
        """Testa execução de ação com parâmetros válidos.

        action_info com name via params.
        """
        from tools.registry import ActionRegistry
        from core.security import SecurityManager
        from tools.actions import build_registry

        security = SecurityManager(mode="strict")
        registry = build_registry(security=security)
        orch = Orchestrator(
            providers=[StaticProvider("test", "ok")],
            action_registry=registry,
        )
        result = await orch.execute_action(
            "action_info",
            params={"name": "system_info"},
            role="admin",
        )
        assert result is not None
        assert "name" in result
        assert result["name"] == "system_info"

    async def test_execute_action_action_list(self, tmp_path: Path) -> None:
        from tools.registry import ActionRegistry
        from core.security import SecurityManager
        from tools.actions import build_registry

        security = SecurityManager(mode="strict")
        registry = build_registry(security=security)
        orch = Orchestrator(
            providers=[StaticProvider("test", "ok")],
            action_registry=registry,
        )
        result = await orch.execute_action("action_list", role="admin")
        assert result is not None
        assert "actions" in result
        assert len(result["actions"]) == 132

    async def test_execute_action_without_registry_raises(self, tmp_path: Path) -> None:
        orch = Orchestrator(providers=[StaticProvider("test", "ok")])
        with pytest.raises(RuntimeError, match="ActionRegistry não disponível"):
            await orch.execute_action("system_info", role="admin")

    async def test_execute_action_denied_role(self, tmp_path: Path) -> None:
        from tools.registry import ActionRegistry
        from core.security import SecurityManager
        from tools.actions import build_registry

        security = SecurityManager(mode="strict")
        registry = build_registry(security=security)
        orch = Orchestrator(
            providers=[StaticProvider("test", "ok")],
            action_registry=registry,
        )
        # Role "agent" sem permissão deve retornar None
        result = await orch.execute_action("system_info", role="agent")
        assert result is None

    async def test_set_action_registry(self, tmp_path: Path) -> None:
        from tools.registry import ActionRegistry
        from core.security import SecurityManager
        from tools.actions import build_registry

        security = SecurityManager(mode="strict")
        registry = build_registry(security=security)
        orch = Orchestrator(providers=[StaticProvider("test", "ok")])
        assert orch.action_registry is None
        orch.set_action_registry(registry)
        assert orch.action_registry is not None
        assert orch.action_registry.metrics.actions == 132

    async def test_execute_action_after_set_registry(self, tmp_path: Path) -> None:
        from tools.registry import ActionRegistry
        from core.security import SecurityManager
        from tools.actions import build_registry

        security = SecurityManager(mode="strict")
        registry = build_registry(security=security)
        orch = Orchestrator(providers=[StaticProvider("test", "ok")])
        orch.set_action_registry(registry)
        result = await orch.execute_action("system_info", role="admin")
        assert result is not None
        assert "system" in result



# ===========================================================================
# Anti-falso-sucesso da Agenda (08/10 — IDs 769-782)
# ===========================================================================

@pytest.mark.asyncio
class TestFalsoSucessoDaAgenda:
    """Erros REAIS do chat do dono em 08/10: 'crie um evento para as 7:00'
    caiu no LLM (faltava a palavra 'evento' na rota determinística) e a
    gemma (1) ECOU uma confirmação VELHA do histórico como se fosse nova e
    (2) respondeu 'Compromisso criado com sucesso' sem executar NADA — a
    agenda seguia vazia. E o 'sim' dele sem pendência caía no LLM de novo."""

    def test_fake_action_reason_pega_eco_e_sucesso_inventado(self) -> None:
        from core.orchestrator import fake_action_reason

        assert fake_action_reason(
            "✍️ Confirmar: criar o compromisso 'X' em 2026-10-08 07:00. "
            "Responda 'sim' para executar"
        )
        assert fake_action_reason(
            "Compromisso criado com sucesso. Estado verificado."
        )
        assert fake_action_reason(
            "Marquei o compromisso dentista para amanhã às 15h."
        )
        # respostas legítimas do dia a dia passam
        assert fake_action_reason("Amanhã estará ensolarado, 25 °C.") == ""
        assert (
            fake_action_reason(
                "Para criar um compromisso, escreva 'crie um evento ...'"
            )
            == ""
        )
        assert fake_action_reason("") == ""

    def test_falso_sucesso_de_midia_e_casa_tambem_e_pego(self) -> None:
        """17/11: 'Radio ligada com sucesso' e 'Volume definido para 20%'
        vinham de conversa comum (cache vivo) e passavam pelo guarda, que
        só conhecia agenda/compromisso. A rota de ação real responde a
        partir do retorno do player (intents._formata_radio)."""
        from core.orchestrator import fake_action_reason

        for inventada in (
            "Radio ligada com sucesso.",
            "Rádio ligada com sucesso.",
            "As luzes foram acesas com sucesso.",
            "Tomada desligada com sucesso.",
            "Volume definido para 20%.",
            "Volume ajustado para 20%.",
            "O volume foi alterado para 50%.",
        ):
            assert fake_action_reason(inventada), inventada
        # respostas REAIS da rota de ação continuam passando
        for legitima in (
            "📻 Rádio tocando (volume 50%).",
            "🔊 Volume da rádio: 20%.",
            "📻 Rádio parada.",
            "🔇 Não consegui acionar a rádio: player fora do ar.",
            "💡 3 acesa(s) de 5 luzes.",
            # status/estado de conversa não é promessa de execução
            "A rádio está ligada agora.",
            "As luzes estão acesas.",
        ):
            assert fake_action_reason(legitima) == "", legitima

    async def test_llm_que_finge_executar_e_trocado_na_rest(
        self, tmp_path: Path
    ) -> None:
        from core.orchestrator import FAKE_ACTION_MESSAGE
        from core.security import SecurityManager
        from tools.actions import build_registry

        history = _history(tmp_path)
        provider = RecordingProvider(
            "gemma",
            "✍️ Confirmar: criar o compromisso 'X' em 2026-10-08 07:00. "
            "Responda 'sim' para executar (a confirmação vale por 2 minutos).",
        )
        orch = Orchestrator(
            providers=[provider],
            history=history,
            cache=_cache(tmp_path),
            action_registry=build_registry(
                security=SecurityManager(mode="strict")
            ),
        )
        result = await orch.process(
            "alex", "guardian",
            "qual sua opinião sobre agenda de viagens?",
            role="admin",
        )
        assert result.route in ("llm", "fallback")
        assert result.message == FAKE_ACTION_MESSAGE
        assert "Confirmar:" not in result.message
        # o histórico guarda a resposta HONESTA, nunca o eco da confirmação
        msgs = history.get_history("alex", "guardian")
        assert msgs[-1].content == FAKE_ACTION_MESSAGE

    async def test_llm_que_finge_executar_e_trocado_no_stream(
        self, tmp_path: Path
    ) -> None:
        from core.orchestrator import FAKE_ACTION_MESSAGE

        provider = RecordingProvider(
            "gemma", "Compromisso criado com sucesso. Estado verificado."
        )
        orch = Orchestrator(
            providers=[provider],
            history=_history(tmp_path),
            action_registry=None,
        )
        done = None
        async for frame in orch.process_stream(
            "alex", "guardian",
            "qual sua opinião sobre agenda de viagens?",
            role="admin",
        ):
            if frame.get("type") == "done":
                done = frame
        assert done is not None, "frame done ausente"
        assert done["content"] == FAKE_ACTION_MESSAGE
        assert "criado com sucesso" not in done["content"]

    async def test_sim_sem_pendencia_responde_honesto_sem_llm(
        self, tmp_path: Path
    ) -> None:
        from core.security import SecurityManager
        from tools.actions import build_registry

        provider = RecordingProvider("gemma", "Compromisso criado com sucesso!")
        orch = Orchestrator(
            providers=[provider],
            history=_history(tmp_path),
            action_registry=build_registry(
                security=SecurityManager(mode="strict")
            ),
        )
        # usuário SEM pendência nenhuma (os stores são globais por user)
        result = await orch.process(
            "sem-pendencia-20261008", "guardian", "sim", role="admin"
        )
        assert result.route == "action_intent"
        assert result.llm_used == "fastpath:confirmacao_sem_pendencia"
        assert "nada pendente" in result.message, result.message
        assert "criado com sucesso" not in result.message
        assert provider.prompts == []  # LLM nunca foi chamado

    async def test_s_curto_sem_pendencia_tambem_e_honesto_no_stream(
        self, tmp_path: Path
    ) -> None:
        from core.security import SecurityManager
        from tools.actions import build_registry

        provider = RecordingProvider("gemma", "Compromisso criado com sucesso!")
        orch = Orchestrator(
            providers=[provider],
            history=_history(tmp_path),
            action_registry=build_registry(
                security=SecurityManager(mode="strict")
            ),
        )
        done = None
        async for frame in orch.process_stream(
            "sem-pendencia-20261008-b", "guardian", "s", role="admin"
        ):
            if frame.get("type") == "done":
                done = frame
        assert done is not None and done["route"] == "action_intent"
        assert "nada pendente" in done["content"], done["content"]
        assert provider.prompts == []


class TestHumanApprovalTTL:
    """Validade configurável do pedido de aprovação (OD_HUMAN_APPROVAL_TTL)."""

    def test_padrao_e_30_minutos(self, monkeypatch) -> None:
        from core.orchestrator import (
            HUMAN_APPROVAL_TTL_PADRAO_MIN,
            ttl_aprovacao_humana,
        )

        monkeypatch.delenv("OD_HUMAN_APPROVAL_TTL", raising=False)
        assert ttl_aprovacao_humana() == HUMAN_APPROVAL_TTL_PADRAO_MIN * 60

    def test_minutos_do_env_e_desligamento(self, monkeypatch) -> None:
        from core.orchestrator import ttl_aprovacao_humana

        monkeypatch.setenv("OD_HUMAN_APPROVAL_TTL", "5")
        assert ttl_aprovacao_humana() == 300
        monkeypatch.setenv("OD_HUMAN_APPROVAL_TTL", "2,5")
        assert ttl_aprovacao_humana() == 150
        for desligado in ("off", "0", "false"):
            monkeypatch.setenv("OD_HUMAN_APPROVAL_TTL", desligado)
            assert ttl_aprovacao_humana() == 0

    def test_pedido_recente_vale_e_antigo_expira(self, monkeypatch) -> None:
        from core.orchestrator import pending_expirado

        monkeypatch.setenv("OD_HUMAN_APPROVAL_TTL", "10")
        agora = 1_800_000_000.0
        recente = {"acao": "ha_device_control", "criado_em": agora - 60}
        antigo = {"acao": "ha_device_control", "criado_em": agora - 3600}

        assert pending_expirado(recente, agora=agora) == ""
        aviso = pending_expirado(antigo, agora=agora)
        assert "expirada" in aviso and "10 min" in aviso

    def test_sem_criado_em_nunca_expira(self, monkeypatch) -> None:
        # Checkpoints gravados antes da expiração existir não podem morrer.
        from core.orchestrator import pending_expirado

        monkeypatch.setenv("OD_HUMAN_APPROVAL_TTL", "1")
        assert pending_expirado({"acao": "x"}, agora=1_800_000_000.0) == ""
        assert pending_expirado({"acao": "x"}, agora=1_800_000_000.0) == ""

    def test_ttl_desligado_nao_expira(self, monkeypatch) -> None:
        from core.orchestrator import pending_expirado

        monkeypatch.setenv("OD_HUMAN_APPROVAL_TTL", "off")
        antigo = {"acao": "x", "criado_em": 0.0}
        assert pending_expirado(antigo, agora=1_800_000_000.0) == ""


class TestAlvoDoPedidoDeAprovacao:
    """O pedido de aprovação precisa dizer QUAL dispositivo será acionado.

    O `alvo` do resolvedor de intenção perde o substantivo de propósito
    ('liga a luz da cozinha' → 'da cozinha'), e usado sozinho o card mostrava
    'ligar dispositivo do lar: da cozinha' — o dono não sabia o que aprovava.
    """

    def test_alvo_falado_mantem_o_substantivo(self) -> None:
        from core.orchestrator import _alvo_falado_ha

        assert _alvo_falado_ha("liga a luz da cozinha") == "luz da cozinha"
        assert _alvo_falado_ha("desliga a tomada do servidor") == "tomada do servidor"
        assert _alvo_falado_ha("acende a luz do quarto por favor") == "luz do quarto"
        assert _alvo_falado_ha("liga a TV agora") == "TV"
        assert _alvo_falado_ha("por favor, desliga o ventilador") == "ventilador"

    def test_frase_sem_verbo_no_comeco_cai_no_alvo_de_sempre(self) -> None:
        from core.orchestrator import _alvo_falado_ha

        assert _alvo_falado_ha("") == ""
        assert _alvo_falado_ha("a luz da cozinha") == ""
        assert _alvo_falado_ha("liga " + "x" * 80) == ""

    def test_pedido_de_ha_mostra_o_alvo_completo(self) -> None:
        from core.orchestrator import Orchestrator

        pedido = Orchestrator._pedido_de_aprovacao(
            "ha_device_control",
            {"entity_id": "switch.luz_cozinha", "on": True, "alvo": "da cozinha"},
            "liga a luz da cozinha",
        )
        assert pedido["acao"] == "ha_device_control"
        assert pedido["detalhes"] == "ligar dispositivo do lar: luz da cozinha"

    def test_desligar_aparece_no_pedido(self) -> None:
        from core.orchestrator import Orchestrator

        pedido = Orchestrator._pedido_de_aprovacao(
            "ha_device_control",
            {"entity_id": "switch.tv", "on": False, "alvo": "sala"},
            "desliga a TV da sala",
        )
        assert pedido["detalhes"] == "desligar dispositivo do lar: TV da sala"

    def test_outras_acoes_seguem_intocadas(self) -> None:
        from core.orchestrator import Orchestrator

        pedido = Orchestrator._pedido_de_aprovacao(
            "google_calendar_create",
            {"titulo": "teste_prova", "quando": "amanha 15h"},
            "cria um compromisso teste_prova amanha as 15 horas",
        )
        assert pedido["detalhes"] == "criar compromisso na agenda: teste_prova"


# ===========================================================================
# Cache de conversa — P0 de 17/11: não servir resposta inventada
# ===========================================================================

@pytest.mark.asyncio
class TestCacheDeConversa:
    """O cache é lido ANTES das guardas do turno; sem checagem na leitura uma
    resposta inventada (ou de um dia de cota estourada) voltava para sempre.

    Regra do dono (17/11): "o guarda atual só bloqueia comando de action" —
    aqui ficam os três buracos fechados: (1) invenção alegando verificação,
    (2) resposta do modelo local (palpite do momento) entrando no cache e
    (3) entrada envenenada já gravada sendo servida.
    """

    PERGUNTA = "me fale sobre o mar de Ubatuba"

    async def test_assinatura_da_guardia_nao_bloqueia_o_cache(
        self, tmp_path: Path
    ) -> None:
        """"Estado verificado." é a assinatura da Guardian no prompt de
        personalidade (agents/nicky_virthy/personality.py), não prova de
        invenção: banir a frase recusava 28 de 145 entradas do cache vivo.
        """
        from core.orchestrator import cache_failure_reason

        resposta = "Os papéis são admin, agent, familia, user e router. Estado verificado."
        provider = RecordingProvider("gemini", resposta)
        cache = _cache(tmp_path)
        orch = Orchestrator(
            providers=[provider], history=_history(tmp_path), cache=cache
        )

        await orch.process("alex", "guardian", self.PERGUNTA)

        assert cache_failure_reason(resposta) == ""
        assert cache.get(
            self.PERGUNTA, profile="guardian", user_id="alex"
        ) == resposta

    async def test_aviso_do_turno_cacheado_vira_miss_e_e_apagado(
        self, tmp_path: Path
    ) -> None:
        """"⚠️ Não executei nada…" não é conhecimento: cacheado, repetir a
        frase mostraria o aviso em vez de tentar a rota de ação de novo."""
        aviso = (
            "⚠️ Não executei nada — compromisso só é criado pela rota de ação: "
            "você vê a confirmação e responde 'sim'."
        )
        cache = _cache(tmp_path)
        cache.set(self.PERGUNTA, aviso, profile="guardian", user_id="alex")
        provider = RecordingProvider("gemini", "resposta nova")
        orch = Orchestrator(
            providers=[provider], history=_history(tmp_path), cache=cache
        )

        result = await orch.process("alex", "guardian", self.PERGUNTA)

        assert result.message == "resposta nova"
        assert len(provider.prompts) == 1
        assert cache.get(
            self.PERGUNTA, profile="guardian", user_id="alex"
        ) == "resposta nova"

    async def test_guarda_nao_quebra_o_cache_normal(self, tmp_path: Path) -> None:
        """Resposta comum (inclusive do modelo local) continua cacheável.

        A guarda é sobre INVENSÃO detectável, não sobre qual modelo
        respondeu: bloquear o 3B inteiro apagaria o cache nos dias de cota
        estourada sem evidência de que o palpite fosse errado.
        """
        provider = RecordingProvider("gemma-local", "O mar está calmo hoje.")
        cache = _cache(tmp_path)
        orch = Orchestrator(
            providers=[provider], history=_history(tmp_path), cache=cache
        )

        await orch.process("alex", "guardian", self.PERGUNTA)

        assert cache.get(
            self.PERGUNTA, profile="guardian", user_id="alex"
        ) == "O mar está calmo hoje."

    async def test_resposta_de_nuvem_continua_sendo_cacheada(
        self, tmp_path: Path
    ) -> None:
        provider = RecordingProvider("gemini", "O mar de Ubatuba é calmo.")
        cache = _cache(tmp_path)
        orch = Orchestrator(
            providers=[provider], history=_history(tmp_path), cache=cache
        )

        await orch.process("alex", "guardian", self.PERGUNTA)
        assert cache.get(
            self.PERGUNTA, profile="guardian", user_id="alex"
        ) == "O mar de Ubatuba é calmo."

        # segunda vez: não chama o modelo
        outro = RecordingProvider("gemini", "não deveria ser chamado")
        orch._providers = [outro]
        result = await orch.process("alex", "guardian", self.PERGUNTA)
        assert result.cached is True
        assert outro.prompts == []

    async def test_entrada_envenenada_e_servida_nao_mais(self, tmp_path: Path) -> None:
        cache = _cache(tmp_path)
        cache.set(
            self.PERGUNTA,
            "[INFO] Limpeza solicitada no dia 01",
            profile="guardian",
            user_id="alex",
        )
        provider = RecordingProvider("gemini", "resposta nova e limpa")
        orch = Orchestrator(
            providers=[provider], history=_history(tmp_path), cache=cache
        )

        result = await orch.process("alex", "guardian", self.PERGUNTA)

        assert result.message == "resposta nova e limpa"
        assert result.cached is not True
        assert len(provider.prompts) == 1
        # a entrada inválida foi APAGADA; o cache guarda a resposta NOVA
        guardado = cache.get(
            self.PERGUNTA, profile="guardian", user_id="alex"
        )
        assert guardado == "resposta nova e limpa"
        assert "[INFO]" not in (guardado or "")

    async def test_falso_sucesso_cacheado_nao_e_servido(self, tmp_path: Path) -> None:
        cache = _cache(tmp_path)
        cache.set(
            "crie um compromisso às 15h",
            "Compromisso criado com sucesso.",
            profile="guardian",
            user_id="alex",
        )
        provider = RecordingProvider("gemini", "Sobre o que você quer falar?")
        orch = Orchestrator(
            providers=[provider], history=_history(tmp_path), cache=cache
        )

        result = await orch.process("alex", "guardian", "crie um compromisso às 15h")

        assert result.cached is not True

    async def test_aviso_do_anti_falso_sucesso_nao_e_cacheado(
        self, tmp_path: Path
    ) -> None:
        from core.orchestrator import _cacheable

        provider = RecordingProvider("gemini", "Compromisso criado com sucesso.")
        cache = _cache(tmp_path)
        orch = Orchestrator(
            providers=[provider], history=_history(tmp_path), cache=cache
        )

        await orch.process("alex", "guardian", "crie um evento de reunião")

        # o usuário vê o aviso de que nada foi executado...
        assert not _cacheable("⚠️ Não executei nada — compromisso só é criado...")

    async def test_resposta_boa_do_cache_continua_instantanea(
        self, tmp_path: Path
    ) -> None:
        cache = _cache(tmp_path)
        cache.set(
            self.PERGUNTA, "O mar de Ubatuba é calmo.", profile="guardian",
            user_id="alex",
        )
        provider = RecordingProvider("gemini", "não deveria ser chamado")
        orch = Orchestrator(
            providers=[provider], history=_history(tmp_path), cache=cache
        )

        result = await orch.process("alex", "guardian", self.PERGUNTA)

        assert result.route == "cache"
        assert result.message == "O mar de Ubatuba é calmo."
        assert provider.prompts == []
