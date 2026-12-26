"""Local Chinese-CLIP wrapper tests (no model download in unit tests)."""

from __future__ import annotations

import pytest

from backend.services import local_clip
from backend.services.local_clip import (
    LOCAL_CLIP_ENV,
    LocalClipUnavailableError,
    clear_local_clip_cache,
    cosine_similarity,
    local_clip_enabled,
)


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(LOCAL_CLIP_ENV, raising=False)

    assert local_clip_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(LOCAL_CLIP_ENV, value)

    assert local_clip_enabled() is True


def test_cosine_similarity_handles_edges() -> None:
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine_similarity([], []) == 0.0
    assert cosine_similarity([1.0], [1.0, 2.0]) == 0.0
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_empty_input_does_not_load_a_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom():
        raise AssertionError("model must not load for empty input")

    monkeypatch.setattr(local_clip, "_load_model", _boom)
    assert local_clip.embed_texts([]) == []
    assert local_clip.embed_images([]) == []


def test_local_model_dir_takes_precedence_over_repo_id(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local = tmp_path / "models" / "chinese-clip-vit-base-patch16"
    local.mkdir(parents=True)
    (local / "config.json").write_text("{}", encoding="utf-8")
    (local / "pytorch_model.bin").write_bytes(b"weights")
    monkeypatch.setenv("HF_HOME", str(tmp_path))

    assert local_clip.local_model_dir() == local
    assert local_clip.model_source() == str(local)


def test_model_source_falls_back_to_repo_id(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("HF_HOME", str(tmp_path))

    assert local_clip.local_model_dir() is None
    assert local_clip.model_source() == local_clip.MODEL_ID


def test_missing_model_raises_explicit_local_clip_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from transformers import ChineseCLIPModel

    clear_local_clip_cache()

    def _unavailable(*_args, **_kwargs):
        raise OSError("weights missing")

    monkeypatch.setattr(ChineseCLIPModel, "from_pretrained", _unavailable)
    with pytest.raises(LocalClipUnavailableError):
        local_clip._load_model()
    clear_local_clip_cache()
