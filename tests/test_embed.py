"""Tests for backend/ingestion/embed.py. Use a fake model: no download, no network."""
import os

import numpy as np
import pytest

from ingestion.embed import Embedder, EmbeddingError, HashingEmbedder, default_prefixes


class FakeTokenizer:
    def tokenize(self, text):
        return list(text)  # one token per character


class FakeModel:
    """Deterministic stand-in for a sentence-transformers model."""

    def __init__(self, dim=6, out=None):
        self.dim, self.out, self.calls, self.tokenizer = dim, out, [], FakeTokenizer()

    def get_sentence_embedding_dimension(self):
        return self.dim

    def encode(self, texts, batch_size=32, **kwargs):
        self.calls.append({"texts": list(texts), "batch_size": batch_size, **kwargs})
        if self.out is not None:
            return self.out(texts)
        return np.array([[1.0 + (len(t) % 7), 2.0, 3.0 + i, 0.5, 1.0, 2.0][: self.dim] for i, t in enumerate(texts)], dtype=np.float64)


def make(model=None, **kw):
    model = model or FakeModel()
    loads = []

    def loader(name, device):
        loads.append((name, device))
        return model

    return Embedder("intfloat/multilingual-e5-base", model_loader=loader, **kw), model, loads


def test_e5_prefixes_are_applied_for_passages_and_queries():
    emb, model, _ = make()
    emb.embed_passages(["शासन निर्णय", "text"])
    emb.embed_queries(["प्रश्न?"])
    assert model.calls[0]["texts"] == ["passage: शासन निर्णय", "passage: text"]
    assert model.calls[1]["texts"] == ["query: प्रश्न?"]


def test_prefix_defaults_and_overrides():
    assert default_prefixes("intfloat/multilingual-e5-base") == ("query: ", "passage: ")
    assert default_prefixes("some/other-model") == ("", "")
    model = FakeModel()
    emb = Embedder("some/other-model", model_loader=lambda n, d: model)
    emb.embed_passages(["abc"])
    assert model.calls[0]["texts"] == ["abc"]
    emb2 = Embedder("x", query_prefix="Q:", passage_prefix="P:", model_loader=lambda n, d: model)
    emb2.embed_queries(["a"])
    emb2.embed_passages(["b"])
    assert [c["texts"] for c in model.calls[1:]] == [["Q:a"], ["P:b"]]


def test_output_is_float32_matrix_in_input_order():
    emb, _, _ = make()
    out = emb.embed_passages(["a", "bb", "ccc"])
    assert out.dtype == np.float32 and out.shape == (3, 6)
    assert out[2, 2] == 5.0  # row i uses position i


def test_batch_size_is_forwarded_and_embeddings_requested_normalised():
    emb, model, _ = make(batch_size=7)
    emb.embed_passages(["a"])
    assert model.calls[0]["batch_size"] == 7 and model.calls[0]["normalize_embeddings"] is True


def test_model_is_loaded_once_and_lazily():
    emb, _, loads = make()
    assert not emb.is_loaded and loads == []
    emb.embed_passages(["a"])
    emb.embed_queries(["b"])
    emb.embed_passages(["c", "d"])
    assert emb.dim == 6
    assert len(loads) == 1 and emb.is_loaded


def test_empty_input_returns_empty_matrix_without_loading_model():
    emb, model, loads = make()
    out = emb.embed_passages([])
    assert out.shape[0] == 0 and loads == [] and model.calls == []


@pytest.mark.parametrize("bad", [[""], ["ok", "   "], ["ok", "\n"]])
def test_blank_texts_rejected(bad):
    emb, model, _ = make()
    with pytest.raises(ValueError):
        emb.embed_passages(bad)
    assert model.calls == []


@pytest.mark.parametrize("bad", ["a single string", [1, 2], ["ok", None]])
def test_wrong_input_types_rejected(bad):
    emb, _, _ = make()
    with pytest.raises(TypeError):
        emb.embed_queries(bad)


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_non_finite_values_are_rejected(value):
    emb, _, _ = make(FakeModel(out=lambda t: np.full((len(t), 6), value)))
    with pytest.raises(EmbeddingError, match="NaN or infinite"):
        emb.embed_passages(["a"])


def test_wrong_row_count_ndim_and_dimension_are_rejected():
    emb, _, _ = make(FakeModel(out=lambda t: np.ones((len(t) + 1, 6))))
    with pytest.raises(EmbeddingError, match="expected 1 vectors"):
        emb.embed_passages(["a"])
    emb, _, _ = make(FakeModel(out=lambda t: np.ones(6)))
    with pytest.raises(EmbeddingError, match="2-D"):
        emb.embed_passages(["a"])
    emb, _, _ = make(FakeModel(dim=6, out=lambda t: np.ones((len(t), 4))))
    with pytest.raises(EmbeddingError, match="dimension"):
        emb.embed_passages(["a"])


def test_dimension_change_between_calls_is_detected():
    state = {"dim": 4}
    model = FakeModel(dim=4, out=lambda t: np.ones((len(t), state["dim"])))
    model.get_sentence_embedding_dimension = lambda: None  # force dimension to be learned from output
    emb, _, _ = make(model)
    emb.embed_passages(["a"])
    state["dim"] = 5
    with pytest.raises(EmbeddingError, match="dimension"):
        emb.embed_passages(["b"])


def test_non_numeric_output_is_rejected():
    emb, _, _ = make(FakeModel(out=lambda t: [["x", "y"]] * len(t)))
    with pytest.raises(EmbeddingError):
        emb.embed_passages(["a"])


def test_model_loading_failure_is_wrapped():
    def boom(name, device):
        raise OSError("no network")

    emb = Embedder("intfloat/multilingual-e5-base", model_loader=boom)
    with pytest.raises(EmbeddingError, match="could not load"):
        emb.embed_passages(["a"])
    assert not emb.is_loaded


def test_missing_sentence_transformers_gives_install_hint():
    def missing(name, device):
        raise ImportError("sentence_transformers")

    emb = Embedder("m", model_loader=missing)
    with pytest.raises(EmbeddingError, match="requirements.txt"):
        emb.embed_queries(["a"])


def test_encode_failure_is_wrapped():
    def fail(texts):
        raise RuntimeError("out of memory")

    emb, _, _ = make(FakeModel(out=fail))
    with pytest.raises(EmbeddingError, match="out of memory"):
        emb.embed_passages(["a"])


def test_invalid_batch_size_rejected():
    with pytest.raises(ValueError):
        Embedder("m", batch_size=0)


def test_count_tokens_uses_model_tokenizer():
    emb, _, _ = make()
    assert emb.count_tokens("abcd") == 4
    emb2 = Embedder("m", model_loader=lambda n, d: type("M", (), {"encode": lambda *a, **k: None})())
    with pytest.raises(EmbeddingError):
        emb2.count_tokens("x")


# ----------------------------------------------------------------- HashingEmbedder (offline stand-in)
def test_hashing_embedder_is_deterministic_unit_norm_and_finite():
    h = HashingEmbedder(64)
    a, b = h.embed_passages(["शासन निर्णय आहे", "Test text"]), h.embed_passages(["शासन निर्णय आहे", "Test text"])
    assert np.array_equal(a, b) and a.shape == (2, 64) and a.dtype == np.float32
    assert np.allclose(np.linalg.norm(a, axis=1), 1.0, atol=1e-5) and np.isfinite(a).all()


def test_hashing_embedder_similarity_follows_shared_words():
    h = HashingEmbedder(512)
    q, same, other = h.embed_queries(["निधी वितरण मान्यता"])[0], h.embed_passages(["निधी वितरण मान्यता देण्यात येत आहे"])[0], h.embed_passages(["completely different english sentence"])[0]
    assert float(q @ same) > float(q @ other)


def test_hashing_tokeniser_keeps_marathi_words_whole_and_strips_punctuation():
    assert HashingEmbedder._tokens("मराठी, भाषा. (१) \"Test\"!") == ["मराठी", "भाषा", "१", "test"]


def test_hashing_embedder_validates_input_like_real_embedder():
    h = HashingEmbedder()
    assert h.embed_passages([]).shape[0] == 0
    with pytest.raises(ValueError):
        h.embed_passages([" "])
    with pytest.raises(TypeError):
        h.embed_passages("abc")


# ----------------------------------------------------------------- real model (manual)
@pytest.mark.requires_model
@pytest.mark.skipif(os.environ.get("RUN_MODEL_TESTS") != "1", reason="set RUN_MODEL_TESTS=1 to download and run the real model")
def test_real_e5_model_produces_valid_multilingual_vectors():
    emb = Embedder("intfloat/multilingual-e5-base")
    out = emb.embed_passages(["निधी वितरण करण्यास मान्यता देण्यात आली.", "Approval was given to release the funds."])
    assert out.shape == (2, 768) and np.isfinite(out).all()
    q = emb.embed_queries(["funds approval"])[0]
    unrelated = emb.embed_passages(["The weather is sunny today."])[0]
    assert float(q @ out[1]) > float(q @ unrelated)
