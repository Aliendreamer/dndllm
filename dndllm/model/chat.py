"""Load a checkpoint into Ollama for chat (phase6 design D7): the chat format the model was
trained on, its end markers as stop words, greedy answers, and a default system line."""

from __future__ import annotations

from pathlib import Path

from dndllm.model.export import write_gguf
from dndllm.model.ollama_check import OllamaError, OllamaServer
from dndllm.tokenizer.train import EOT
from dndllm.training.checkpoints import run_model
from dndllm.training.pairs import IM_START
from dndllm.training.samples import IM_END

# ChatML, one turn, as stage 3 trained it (training.pairs.prompt_text)
CHAT_TEMPLATE = (
    f"{{{{ if .System }}}}{IM_START}system\n{{{{ .System }}}}{IM_END}\n{{{{ end }}}}"
    f"{IM_START}user\n{{{{ .Prompt }}}}{IM_END}\n{IM_START}assistant\n"
)
STOP = [IM_END, EOT]


def load_into_ollama(
    server: OllamaServer,
    checkpoint: Path,
    train_config: Path,
    name: str,
    system: str,
    *,
    replace: bool = False,
) -> Path:
    """Export `checkpoint` next to its run and create the Ollama model `name`; returns the GGUF."""
    checkpoint = Path(checkpoint)
    if not replace and {name, f"{name}:latest"} & set(server.model_names()):
        raise OllamaError(f"Ollama already has a model {name}; pass --replace to replace it")
    loaded = run_model(checkpoint, Path(train_config), "cpu")  # the export reads the weights
    gguf = checkpoint.parent.parent / "export" / f"{checkpoint.stem}.gguf"
    gguf.parent.mkdir(parents=True, exist_ok=True)
    write_gguf(loaded.model, loaded.cfg.tokenizer_dir, gguf)
    parameters = {"stop": STOP, "temperature": 0, "num_ctx": loaded.cfg.model.context}
    server.create(name, gguf, template=CHAT_TEMPLATE, system=system, parameters=parameters)
    return gguf
