"""
OMEGA DRAKON • CORE
Tecnologia que respira.
Módulo: core/query_router.py
Descrição: Query Router (I4) — classificador leve que roteia a query para
           a estratégia ótima (direct, tool, rag, hybrid, llm_only).
Interface Viva: Nicky Virthy
Arquiteto: Alex Projeti

Baseado em:
  - I4 do roadmap: Query Router (classificador leve → estratégia)
  - ROADMAP_ABSORCAO.md Fase 9-10 item I4
"""

from __future__ import annotations

import hashlib
import json
import os
import pickle
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

from core.logger import get_logger
from core.embeddings import EmbeddingProvider, get_embedding_provider

__signature__ = "OD // CORE"

_log = get_logger("omega.core.query_router")

# Estratégias disponíveis
STRATEGY_DIRECT = "direct"
STRATEGY_TOOL = "tool"
STRATEGY_RAG = "rag"
STRATEGY_HYBRID = "hybrid"
STRATEGY_LLM_ONLY = "llm_only"

ALL_STRATEGIES = [
    STRATEGY_DIRECT,
    STRATEGY_TOOL,
    STRATEGY_RAG,
    STRATEGY_HYBRID,
    STRATEGY_LLM_ONLY,
]

# Configuração via env (lidos no __post_init__)
DEFAULT_MODEL_PATH = "data/query_router/model.pkl"
DEFAULT_FEATURES_PATH = "data/query_router/features.pkl"
DEFAULT_TRAINING_PATH = "data/query_router/training.jsonl"
DEFAULT_CONFIDENCE_THRESHOLD = 0.7
DEFAULT_FALLBACK_STRATEGY = STRATEGY_HYBRID


@dataclass(slots=True)
class RouterConfig:
    """Configuração do Query Router."""
    model_path: str = DEFAULT_MODEL_PATH
    features_path: str = DEFAULT_FEATURES_PATH
    training_path: str = DEFAULT_TRAINING_PATH
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD
    fallback_strategy: str = DEFAULT_FALLBACK_STRATEGY
    max_tfidf_features: int = 500
    use_embeddings: bool = True
    retrain_interval: int = 100  # re-treina a cada N exemplos novos

    def __post_init__(self):
        # Override via env vars (lidos no momento da instanciação)
        self.model_path = os.getenv("OD_QUERY_ROUTER_MODEL", self.model_path)
        self.features_path = os.getenv("OD_QUERY_ROUTER_FEATURES", self.features_path)
        self.training_path = os.getenv("OD_QUERY_ROUTER_TRAINING", self.training_path)
        self.confidence_threshold = float(os.getenv("OD_QUERY_ROUTER_CONFIDENCE", str(self.confidence_threshold)))
        self.fallback_strategy = os.getenv("OD_QUERY_ROUTER_FALLBACK", self.fallback_strategy)


@dataclass(slots=True)
class QueryFeatures:
    """Features extraídas de uma query."""
    # Heurísticas (bool/int)
    has_action_intent: bool = False
    is_fact_question: bool = False
    has_entity: bool = False
    query_length_tokens: int = 0
    recent_tool_use: bool = False
    
    # Categóricos (one-hot via dict)
    profile: str = ""
    role: str = ""
    
    # Vetoriais
    tfidf_vector: Optional[np.ndarray] = None
    embedding: Optional[np.ndarray] = None
    
    # Metadata
    extracted_at: float = field(default_factory=time.time)


# Stopwords PT — conjunto de MÓDULO, compartilhado por todas as extrações.
STOPWORDS_PT: frozenset[str] = frozenset({
    'a', 'o', 'as', 'os', 'de', 'da', 'do', 'das', 'dos',
    'e', 'em', 'na', 'no', 'nas', 'nos', 'um', 'uma',
    'para', 'com', 'por', 'que', 'qual', 'quais',
    'é', 'são', 'foi', 'era', 'tem', 'têm', 'ter',
    'se', 'não', 'mais', 'muito', 'bem', 'mal',
    'uns', 'umas',
})


def tokenizar_pt(text: str) -> list[str]:
    """Tokenização simples PT — FUNÇÃO DE MÓDULO (14/11).

    O `TfidfVectorizer` guardava o método vinculado `extrator._tokenize`; o
    pickle de um método vinculado leva a instância INTEIRA do extrator, que
    tem `threading.Lock()` → o save morria com ``cannot pickle '_thread.lock'``
    (reproduzido em sandbox) e o ``open("wb")`` já tinha truncado o arquivo —
    o boot seguinte falhava com ``Ran out of input`` e o router recomeçava do
    zero a cada reinício (medido em produção, 14/11 15:42). Como função de
    módulo o pickle a referencia por nome, sem levar estado nenhum.
    """
    import re
    text = text.lower()
    text = re.sub(r'[^\w\s]', ' ', text)
    return [t for t in text.split() if t not in STOPWORDS_PT and len(t) > 2]


class FeatureExtractor:
    """Extrator de features para o Query Router."""

    def __init__(self, config: RouterConfig, embedder: Optional[EmbeddingProvider] = None):
        self.config = config
        self._embedder = embedder or get_embedding_provider()
        self._tfidf_vectorizer = None
        self._tfidf_fitted = False
        self._lock = threading.Lock()

        # Stopwords PT para tokenização (módulo — ver tokenizar_pt).
        self._stopwords = STOPWORDS_PT

    def _tokenize(self, text: str) -> list[str]:
        """Tokenização simples PT (delega para a função de módulo)."""
        return tokenizar_pt(text)
    
    def _detect_action_intent(self, text: str) -> bool:
        """Detecta intenção de action (heurística simples)."""
        action_keywords = {
            'liga', 'desliga', 'acende', 'apaga', 'abre', 'fecha',
            'cria', 'adiciona', 'remove', 'deleta', 'apaga',
            'agenda', 'marca', 'lembra', 'notifica',
            'executa', 'roda', 'inicia', 'para', 'reinicia',
            'define', 'configura', 'ajusta', 'muda', 'altera',
        }
        tokens = self._tokenize(text)
        return any(tok in action_keywords for tok in tokens)
    
    def _detect_fact_question(self, text: str) -> bool:
        """Detecta pergunta de fato (heurística)."""
        fact_starters = {
            'qual', 'quais', 'quem', 'onde', 'quando', 'quanto',
            'como', 'por que', 'porque', 'o que', 'qual é',
            'capital', 'população', 'área', 'distância',
        }
        tokens = self._tokenize(text)
        if not tokens:
            return False
        first = tokens[0]
        return first in fact_starters or any(t in fact_starters for t in tokens[:3])
    
    def _detect_entity(self, text: str) -> bool:
        """Detecta entidades conhecidas (heurística simples)."""
        import re
        # IPs, URLs, emails, códigos, capitais conhecidas
        patterns = [
            r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b',  # IP
            r'\b[A-Z]{2,}\d{3,}\b',  # Códigos (SKU, etc)
            r'\b(brasília|paris|londres|tokyo|nova york|berlim)\b',  # Capitais
        ]
        for pat in patterns:
            if re.search(pat, text, re.IGNORECASE):
                return True
        return False
    
    def fit_tfidf(self, texts: list[str]) -> None:
        """Ajusta TF-IDF vectorizer nos textos de treino.

        `tokenizer` é a função de MÓDULO `tokenizar_pt` — nunca o método
        vinculado `self._tokenize` (o pickle do vinculado derruba o save;
        ver o docstring de `tokenizar_pt`).
        """
        from sklearn.feature_extraction.text import TfidfVectorizer
        with self._lock:
            self._tfidf_vectorizer = TfidfVectorizer(
                max_features=self.config.max_tfidf_features,
                tokenizer=tokenizar_pt,
                lowercase=True,
                ngram_range=(1, 2),
            )
            self._tfidf_vectorizer.fit(texts)
            self._tfidf_fitted = True
    
    def extract(
        self,
        text: str,
        profile: str = "",
        role: str = "",
        recent_history: Optional[list[dict]] = None,
    ) -> QueryFeatures:
        """Extrai todas as features de uma query."""
        tokens = self._tokenize(text)
        
        features = QueryFeatures(
            has_action_intent=self._detect_action_intent(text),
            is_fact_question=self._detect_fact_question(text),
            has_entity=self._detect_entity(text),
            query_length_tokens=len(tokens),
            profile=profile,
            role=role,
        )
        
        # Recent tool use
        if recent_history:
            for msg in recent_history[-3:]:
                if msg.get("route", "").startswith("tool") or msg.get("route") == STRATEGY_TOOL:
                    features.recent_tool_use = True
                    break
        
        # TF-IDF
        if self._tfidf_fitted and self._tfidf_vectorizer is not None:
            try:
                tfidf = self._tfidf_vectorizer.transform([text])
                features.tfidf_vector = tfidf.toarray()[0]
            except Exception:
                pass
        
        # Embedding
        if self.config.use_embeddings:
            try:
                features.embedding = self._embedder.embed(text)
            except Exception as exc:
                _log.debug("Embedding extraction failed", error=str(exc))
        
        return features


def _dump_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Grava um pickle em tmp e troca por `os.replace` (nunca trunca o vivo).

    Se o dump falhar, só o `.tmp` fica pela metade — o arquivo anterior
    continua íntegro e o próximo boot consegue carregar o modelo.
    """
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "wb") as f:
            pickle.dump(payload, f)
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


class QueryRouter:
    """
    Query Router (I4) — classifica query e retorna estratégia ótima.
    
    Usa Logistic Regression (sklearn) com features:
    - Heurísticas booleanas (action_intent, fact_question, entity)
    - TF-IDF (500 features, unigrams+bigrams)
    - Embeddings (384-dim, sentence-transformers)
    - Categóricos (profile, role)
    """
    
    def __init__(
        self,
        config: Optional[RouterConfig] = None,
        embedder: Optional[EmbeddingProvider] = None,
    ):
        self.config = config or RouterConfig()
        self._extractor = FeatureExtractor(self.config, embedder)
        self._model = None
        self._classes = None
        self._lock = threading.RLock()
        self._training_examples: list[tuple[str, str]] = []
        self._examples_since_retrain = 0
        #: Aviso de dimensão já emitido? (uma vez, não poluir o log)
        self._dim_aviso = False
        
        # Tenta carregar modelo existente
        if not self._load_model():
            # Se não tem modelo salvo, faz bootstrap training
            _bootstrap_training(self)
    
    def _load_model(self) -> bool:
        """Carrega modelo e vectorizer do disco."""
        model_path = Path(self.config.model_path)
        features_path = Path(self.config.features_path)
        
        if not model_path.exists() or not features_path.exists():
            return False
        
        try:
            with open(model_path, "rb") as f:
                data = pickle.load(f)
                self._model = data["model"]
                self._classes = data["classes"]
            
            with open(features_path, "rb") as f:
                feat_data = pickle.load(f)
                self._extractor._tfidf_vectorizer = feat_data["tfidf_vectorizer"]
                self._extractor._tfidf_fitted = feat_data["tfidf_fitted"]
            
            _log.info("Query Router model loaded", model=str(model_path))
            return True
        except Exception as exc:
            _log.warn("Failed to load Query Router model", error=str(exc))
            return False
    
    def _save_model(self) -> None:
        """Salva modelo e vectorizer no disco (gravação ATÔMICA).

        Escrita atômica (tmp + os.replace) porque o `open("wb")` TRUNCA o
        arquivo vivo antes do dump: com o save falhando no meio, o
        `features.pkl` ficava incompleto e o próximo boot morria com
        ``Ran out of input`` (EOFError do pickle) — o router perdia o
        modelo a cada reinício (medido em produção, 14/11 15:42).
        """
        model_path = Path(self.config.model_path)
        features_path = Path(self.config.features_path)

        try:
            model_path.parent.mkdir(parents=True, exist_ok=True)

            _dump_atomic(model_path, {
                "model": self._model,
                "classes": self._classes,
                "saved_at": time.time(),
            })

            _dump_atomic(features_path, {
                "tfidf_vectorizer": self._extractor._tfidf_vectorizer,
                "tfidf_fitted": self._extractor._tfidf_fitted,
            })

            _log.info("Query Router model saved", model=str(model_path))
        except Exception as exc:
            _log.error("Failed to save Query Router model", error=str(exc))
    
    def _prepare_training_data(self) -> tuple[np.ndarray, np.ndarray]:
        """Prepara matriz de features X e labels y para treino."""
        if not self._training_examples:
            return np.array([]), np.array([])
        
        feature_vectors = []
        labels = []
        
        for text, label in self._training_examples:
            features = self._extractor.extract(text)
            vec = self._features_to_vector(features)
            if vec is not None:
                feature_vectors.append(vec)
                labels.append(label)
        
        if not feature_vectors:
            return np.array([]), np.array([])
        
        return np.vstack(feature_vectors), np.array(labels)
    
    def _features_to_vector(self, features: QueryFeatures) -> Optional[np.ndarray]:
        """Converte QueryFeatures em vetor numérico."""
        parts = []
        
        # Booleanas (0/1)
        parts.append([
            float(features.has_action_intent),
            float(features.is_fact_question),
            float(features.has_entity),
            float(features.recent_tool_use),
            float(features.query_length_tokens) / 100.0,  # normalizado
        ])
        
        # Profile one-hot (simplificado: hash)
        profile_hash = hash(features.profile) % 10 / 10.0
        parts.append([profile_hash])
        
        # TF-IDF
        if features.tfidf_vector is not None:
            parts.append(features.tfidf_vector)
        
        # Embedding
        if features.embedding is not None:
            parts.append(features.embedding)
        
        if not parts:
            return None
        
        return np.concatenate(parts)
    
    def train(self, examples: Optional[list[tuple[str, str]]] = None) -> bool:
        """
        Treina o classificador.
        
        Args:
            examples: Lista de (query, strategy_label). Se None, usa exemplos acumulados.
        
        Returns:
            True se treinou com sucesso.
        """
        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler
        from sklearn.pipeline import Pipeline
        
        with self._lock:
            # Armazena exemplos como (text, label) para re-extrair features depois do TF-IDF fit
            if examples:
                for query, label in examples:
                    if label not in ALL_STRATEGIES:
                        continue
                    self._training_examples.append((query, label))
            
            if len(self._training_examples) < 10:
                _log.warn("Query Router: insufficient training examples", count=len(self._training_examples))
                return False
            
            # Fit TF-IDF vectorizer em todos os textos de treino
            texts = [q for q, _ in self._training_examples]
            self._extractor.fit_tfidf(texts)
            
            # Prepara dados (re-extrai features com TF-IDF já fitted)
            X, y = self._prepare_training_data()
            if X.size == 0:
                return False
            
            # Treina Logistic Regression com pipeline (scaler + classifier)
            # (14/12, CI: `n_jobs` foi REMOVIDO do LogisticRegression nos
            # scikit-learn novos — o pip do CI instala o latest e o passo
            # derrubava com TypeError. O valor era None = default, ou seja,
            # nada de comportamento se perde; sem a kwarg funciona em
            # qualquer versão.)
            self._model = Pipeline([
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(
                    max_iter=1000,
                    class_weight="balanced",
                    random_state=42,
                    solver="lbfgs",
                )),
            ])
            
            self._model.fit(X, y)
            self._classes = self._model.classes_
            self._examples_since_retrain = 0
            
            # Salva
            self._save_model()
            
            _log.info("Query Router trained", examples=len(self._training_examples), classes=list(self._classes))
            return True
    
    def _harmonizar_dimensao(self, vec: np.ndarray) -> Optional[np.ndarray]:
        """Alinha o vetor à dimensão que o modelo carregado espera (18/11).

        O tamanho do vetor depende do AMBIENTE: sem `sentence-transformers`
        (ex.: a suíte roda com o `python3` do sistema, sem o pacote que o
        `.venv` do serviço tem) o `embed()` falha, o embedding sai `None` e o
        vetor vira **101** em vez de **485** — o `predict` passava a levantar
        "X has 101 features, but StandardScaler is expecting 485" em TODA
        chamada, o router caía no fallback e o warning poluía o log (medido
        em 18/11: journal da produção com 0 falhas porque lá o `.venv` tem o
        pacote; suíte, o warning). Em vez de quebrar, completa a CAUDA
        ausente (a parte do embedding, que é o último bloco do vetor) com a
        **média de treino do próprio scaler** — a "entrada neutra": depois do
        StandardScaler ela vira 0, exatamente o ponto médio do treino.

        Se o vetor for MAIOR que o esperado (não dá para adivinhar o que
        cortar), devolve `None` e o chamador usa o fallback, com um único
        aviso no log.
        """
        esperado = int(getattr(self._model, "n_features_in_", 0) or 0)
        if not esperado or vec.size == esperado:
            return vec

        if vec.size < esperado:
            deficit = esperado - vec.size
            try:
                media_treino = np.asarray(
                    self._model.named_steps["scaler"].mean_, dtype=float
                )[-deficit:]
                completo = np.concatenate([vec, media_treino])
            except Exception:  # noqa: BLE001 — pipeline sem scaler nomeado
                completo = np.concatenate([vec, np.zeros(deficit)])
            if not self._dim_aviso:
                _log.info(
                    "Query Router: vetor harmonizado (embedding ausente no ambiente)",
                    recebido=int(vec.size),
                    esperado=esperado,
                    completado_por="media_de_treino",
                )
                self._dim_aviso = True
            return completo

        if not self._dim_aviso:
            _log.warn(
                "Query Router: vetor maior que o modelo — usando fallback",
                recebido=int(vec.size),
                esperado=esperado,
            )
            self._dim_aviso = True
        return None

    def classify(
        self,
        query: str,
        profile: str = "",
        role: str = "",
        recent_history: Optional[list[dict]] = None,
    ) -> str:
        """
        Classifica uma query e retorna a estratégia.
        
        Args:
            query: Texto da query.
            profile: Perfil do usuário.
            role: Papel (admin/user/anonymous).
            recent_history: Últimas mensagens (para feature recent_tool_use).
        
        Returns:
            Estratégia: direct, tool, rag, hybrid, llm_only.
        """
        with self._lock:
            if self._model is None:
                return self.config.fallback_strategy
            
            features = self._extractor.extract(query, profile, role, recent_history)
            vec = self._features_to_vector(features)
            
            if vec is None:
                return self.config.fallback_strategy
            
            # Dimensão do vetor pode divergir do modelo quando o ambiente não
            # tem embedding (ver _harmonizar_dimensao) — alinha antes de
            # predizer em vez de levantar 101-vs-485 em toda chamada.
            vec = self._harmonizar_dimensao(vec)
            if vec is None:
                return self.config.fallback_strategy
            
            try:
                # Predição com probabilidades
                proba = self._model.predict_proba([vec])[0]
                pred_idx = np.argmax(proba)
                confidence = proba[pred_idx]
                predicted = self._classes[pred_idx]
                
                # Threshold de confiança
                if confidence < self.config.confidence_threshold:
                    _log.debug(
                        "Query Router: low confidence, using fallback",
                        confidence=round(confidence, 3),
                        threshold=self.config.confidence_threshold,
                        predicted=predicted,
                    )
                    return self.config.fallback_strategy
                
                return str(predicted)
            except Exception as exc:
                _log.warn("Query Router prediction failed", error=str(exc))
                return self.config.fallback_strategy
    
    def add_training_example(self, query: str, strategy: str) -> None:
        """Adiciona exemplo de treino (para aprendizado online)."""
        with self._lock:
            if strategy not in ALL_STRATEGIES:
                return
            self._training_examples.append((query, strategy))
            self._examples_since_retrain += 1
            
            # Auto-retrain periódico
            if self._examples_since_retrain >= self.config.retrain_interval:
                self.train()
    
    def get_training_stats(self) -> dict[str, Any]:
        """Retorna estatísticas do dataset de treino."""
        with self._lock:
            labels = [lbl for _, lbl in self._training_examples]
            counter = Counter(labels)
            return {
                "total_examples": len(self._training_examples),
                "per_class": dict(counter),
                "classes": list(self._classes) if self._classes is not None else [],
                "model_trained": self._model is not None,
                "examples_since_retrain": self._examples_since_retrain,
            }
    
    def export_training_data(self, path: Optional[str] = None) -> int:
        """Exporta dados de treino para JSONL."""
        export_path = path or self.config.training_path
        Path(export_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(export_path, "w", encoding="utf-8") as f:
            for text, label in self._training_examples:
                f.write(json.dumps({
                    "query": text,
                    "label": label,
                }, ensure_ascii=False) + "\n")
        
        return len(self._training_examples)
    
    def load_training_data(self, path: Optional[str] = None) -> int:
        """Carrega dados de treino de JSONL."""
        load_path = path or self.config.training_path
        if not Path(load_path).exists():
            return 0
        
        count = 0
        with open(load_path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    data = json.loads(line)
                    self._training_examples.append((data["query"], data["label"]))
                    count += 1
                except Exception:
                    continue
        
        if count > 0:
            self.train()  # Re-treina com dados carregados
        
        return count


# Singleton global
_query_router: Optional[QueryRouter] = None
_router_lock = threading.Lock()


def aquecer() -> float:
    """Aquece o caminho quente do roteador ANTES do primeiro usuário.

    Medido em 02/12: a PRIMEIRA mensagem depois de cada restart levava
    ~20 s porque o modelo do `sentence-transformers` (e a primeira
    classificação) eram carregados DENTRO do request; as seguintes levavam
    0,9–2,0 s. Chame no boot (fora do request) para o dono não pagar isso.

    Devolve quantos segundos o aquecimento custou (para o log do launcher).
    """
    inicio = time.perf_counter()
    get_query_router().classify("aquecimento do pipeline de chat")
    return time.perf_counter() - inicio


def get_query_router(config: Optional[RouterConfig] = None, embedder: Optional[EmbeddingProvider] = None) -> QueryRouter:
    """Retorna o Query Router global (singleton)."""
    global _query_router
    
    if _query_router is not None:
        return _query_router
    
    with _router_lock:
        if _query_router is not None:
            return _query_router
        
        _query_router = QueryRouter(config, embedder)
        
        # Tenta carregar dados de treino existentes
        _query_router.load_training_data()
        
        # Se não tem modelo, treina com heurísticas bootstrap
        if _query_router._model is None:
            _bootstrap_training(_query_router)
        
        return _query_router


def _bootstrap_training(router: QueryRouter) -> None:
    """Treino bootstrap com exemplos heurísticos (sem dados históricos)."""
    bootstrap_examples = [
        # Direct
        ("oi", STRATEGY_DIRECT),
        ("olá", STRATEGY_DIRECT),
        ("bom dia", STRATEGY_DIRECT),
        ("tchau", STRATEGY_DIRECT),
        ("obrigado", STRATEGY_DIRECT),
        ("qual a data de hoje", STRATEGY_DIRECT),
        ("que horas são", STRATEGY_DIRECT),
        
        # Tool
        ("liga a luz da sala", STRATEGY_TOOL),
        ("desliga o ar condicionado", STRATEGY_TOOL),
        ("abre a porta", STRATEGY_TOOL),
        ("cria compromisso amanhã 15h", STRATEGY_TOOL),
        ("adiciona evento na agenda", STRATEGY_TOOL),
        ("2 + 2", STRATEGY_TOOL),
        ("quanto é 10 * 5", STRATEGY_TOOL),
        
        # RAG
        ("qual a capital do brasil", STRATEGY_RAG),
        ("quem foi albert einstein", STRATEGY_RAG),
        ("população do japão", STRATEGY_RAG),
        ("distância terra lua", STRATEGY_RAG),
        ("como funciona o motor diesel", STRATEGY_RAG),
        
        # Hybrid
        ("comparar iphone 15 vs samsung s24", STRATEGY_HYBRID),
        ("melhor notebook para programação 2024", STRATEGY_HYBRID),
        ("prós e contras de carro elétrico", STRATEGY_HYBRID),
        
        # LLM Only
        ("escreva um poema sobre o mar", STRATEGY_LLM_ONLY),
        ("me dê uma ideia de presente", STRATEGY_LLM_ONLY),
        ("conte uma piada", STRATEGY_LLM_ONLY),
        ("qual sua opinião sobre IA", STRATEGY_LLM_ONLY),
    ]
    
    router.train(bootstrap_examples)
    _log.info("Query Router bootstrap training completed", examples=len(bootstrap_examples))


def reset_query_router() -> None:
    """Reseta o router global (útil para testes)."""
    global _query_router
    with _router_lock:
        _query_router = None