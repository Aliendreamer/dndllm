# dndllm

Train our own Dungeons & Dragons language model **from scratch** on a single
8 GB consumer GPU, and build the tools to watch it learn.

Inspired by [Lyra](https://github.com/luka0x12/Lyra), a 326M-parameter model
pretrained from scratch on one RTX 3060 Ti.

> **Status:** planning. No code yet. See [ROADMAP.md](ROADMAP.md).

## The idea

A small model can't learn English from a few D&D books (~4M tokens), so
training happens in three stages:

1. **Pretrain** on general English text (billions of tokens) so it learns
   language.
2. **Domain training** on D&D sourcebooks, mixed with some general text, so
   it learns D&D content and voice.
3. **Instruction tuning** on D&D question-and-answer pairs, so it answers
   like an assistant.

We prove the pipeline on a small model (~125M parameters) before the full
Lyra-size run (~350M).

## Observation

Part of the project is building our own tools to see what's happening:

- a live training dashboard;
- per-run metric logs;
- sample generations at each checkpoint;
- separate scores on general and D&D text;
- a D&D quiz;
- side-by-side run comparison.

## Hardware

- NVIDIA RTX 5070 Laptop GPU (8 GB VRAM)
- 64 GB RAM
- WSL2 (Linux)

## Data and copyright

The D&D material comes from commercial sourcebooks and is used for personal
training only. Source data, processed datasets, checkpoints and model weights
are **never committed or published**: they live in git-ignored folders
(`data/`, `runs/`, `checkpoints/`). Only code, configs and docs are in this
repository.

## How we work

- Changes are planned and tracked with [OpenSpec](https://github.com/Fission-AI/OpenSpec)
  in `openspec/`: propose, apply, archive.
- Python is managed with [uv](https://docs.astral.sh/uv/).
- Agent workflow and conventions: [CLAUDE.md](CLAUDE.md).

## License

Code is released under the [Apache License 2.0](LICENSE); see also
[NOTICE](NOTICE). This license does not cover any D&D source material or
anything trained or derived from it.
