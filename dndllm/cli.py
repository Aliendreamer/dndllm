"""Command-line entry point for dndllm.

Heavy imports (torch) happen inside the handlers so `dndllm --help` stays fast.
"""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

NO_GPU_HINT = (
    "CUDA not available: check the GPU (`dndllm gpu-check`), run outside the sandbox on WSL2, "
    "or use --device cpu."
)


def _fail(message: str, hint: str) -> int:
    """One FAIL line (first line of the message) and one hint line; never a traceback."""
    print(f"FAIL  {(message.splitlines() or ['unknown error'])[0]}")
    print(f"      {hint}")
    return 1


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _gpu_check(args: argparse.Namespace) -> int:
    from dndllm.env import gpu_check

    return gpu_check.run(json_output=args.json)


def _trial_run(args: argparse.Namespace) -> int:
    from dndllm.trial_run.train import NoGpuError, format_report, run_trial

    try:
        result = run_trial(
            device=args.device,
            steps=args.steps,
            use_compile=args.compile,
            seed=args.seed,
            lr=args.lr,
        )
    except NoGpuError:
        print(f"FAIL  {NO_GPU_HINT}")
        return 1
    except Exception as exc:  # broken GPU stack (arch, Triton, compiler…): one line, no traceback
        return _fail(
            f"{type(exc).__name__}: {exc}",
            "run `dndllm gpu-check` for details, or try --no-compile / --device cpu",
        )
    print(format_report(result))
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(asdict(result), indent=2) + "\n")
        print(f"  summary written to {out}", file=sys.stderr)
    return 0 if result.passed else 1


def _load_config(load, path: str):
    """The loaded config, or the exit code after a one-line error."""
    from dndllm.config_util import ConfigError

    try:
        return load(path)
    except FileNotFoundError:
        return _fail(f"config not found: {path}", "pass --config <path>")
    except ConfigError as exc:
        return _fail(str(exc), f"fix {path}")


def _corpus(args: argparse.Namespace) -> int:
    from dndllm.corpus import fetch
    from dndllm.corpus.build import BuildError, build_corpus, corpus_status
    from dndllm.corpus.config import load_config
    from dndllm.corpus.report import format_shard, format_status, status_json

    cfg = _load_config(load_config, args.config)
    if isinstance(cfg, int):
        return cfg

    if args.corpus_command == "status":
        try:
            statuses = corpus_status(cfg)
        except BuildError as exc:
            return _fail(str(exc), "nothing was changed")
        print(status_json(statuses) if args.json else format_status(statuses))
        return 0

    print(f"dndllm corpus build → {cfg.out_dir} (token counts are estimates)")
    resume = "re-run the same command to resume (finished shards are kept)"
    try:
        with fetch.HubFetcher(cfg.out_dir / "raw") as fetcher:
            build_corpus(
                cfg,
                fetcher,
                sources=args.source,
                on_shard=lambda *shard: print(format_shard(*shard), flush=True),
            )
    except BuildError as exc:
        return _fail(str(exc), "finished shards are untouched; fix the config and re-run")
    except KeyboardInterrupt:
        print(f"interrupted: {resume}")
        return 130
    except Exception as exc:  # network, Hub or disk problems: one line, no traceback
        return _fail(f"{type(exc).__name__}: {exc}", resume)
    print(format_status(corpus_status(cfg)))
    return 0


def _dnd(args: argparse.Namespace) -> int:
    from dndllm.dnd import build, config, report

    return _build_documents(args, config.load_config, build.build_documents, report.format_build)


def _cosmere(args: argparse.Namespace) -> int:
    from dndllm.cosmere import build, config, report

    return _build_documents(args, config.load_config, build.build_documents, report.format_build)


def _build_documents(args: argparse.Namespace, load_config, build_documents, format_build) -> int:
    from dndllm.documents import BuildError

    cfg = _load_config(load_config, args.config)
    if isinstance(cfg, int):
        return cfg
    try:
        result = build_documents(cfg)
    except BuildError as exc:
        return _fail(str(exc), f"fix {args.config} or the source folder; no documents were written")
    print(format_build(result, str(cfg.out_dir)))
    return 0


QA_RESUME = "stored replies are kept: run the same command again to continue"


def _qa_progress(done: int, total: int, doc: dict) -> None:
    if done % 100 == 0 or done == total:
        print(f"  {done:,}/{total:,} documents", file=sys.stderr, flush=True)


def _qa(args: argparse.Namespace) -> int:
    from dndllm.config_util import ConfigError
    from dndllm.documents import BuildError
    from dndllm.qa import client as qa_client
    from dndllm.qa.config import load_config

    cfg = _load_config(load_config, args.config)
    if isinstance(cfg, int):
        return cfg
    model = qa_client.OllamaClient(
        cfg.ollama_url, cfg.model, keep_alive=cfg.keep_alive, seed=cfg.seed
    )
    try:
        if args.qa_command == "pilot":
            from dndllm.qa.pilot import PILOT_FILE, format_pilot, run_pilot

            result = run_pilot(cfg, model, sample=args.sample)
            print(format_pilot(result, str(cfg.out_dir / PILOT_FILE)))
        else:
            from dndllm.qa.build import build_pairs
            from dndllm.qa.report import format_build

            built = build_pairs(cfg, model, on_progress=_qa_progress)
            print(format_build(built, str(cfg.out_dir)))
    except qa_client.ModelError as exc:
        return _fail(str(exc), f"check Ollama and ollama_url in {args.config}; {QA_RESUME}")
    except (BuildError, ConfigError, FileNotFoundError) as exc:
        return _fail(str(exc), f"fix {args.config} or the document builds; no pairs were written")
    except OSError as exc:  # disk full, permissions… while storing replies or writing pairs
        return _fail(
            f"{type(exc).__name__}: {exc}", f"check disk space and permissions; {QA_RESUME}"
        )
    except KeyboardInterrupt:
        print(f"interrupted: {QA_RESUME}")
        return 130
    return 0


def build_parser() -> argparse.ArgumentParser:
    from dndllm.corpus.sources import SOURCE_KINDS  # light: stdlib-only module

    parser = argparse.ArgumentParser(
        prog="dndllm", description="Train and inspect our tabletop-RPG language model."
    )
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    gpu = sub.add_parser("gpu-check", help="check the GPU can train with our stack")
    gpu.add_argument("--json", action="store_true", help="print one JSON object instead of a table")
    gpu.set_defaults(handler=_gpu_check)

    trial = sub.add_parser("trial-run", help="train a tiny throwaway model to check training works")
    trial.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    trial.add_argument(
        "--steps", type=_positive_int, default=None, help="override the preset's step count"
    )
    trial.add_argument(
        "--compile",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="use torch.compile (default: on for cuda, off for cpu)",
    )
    trial.add_argument("--seed", type=int, default=0)
    trial.add_argument("--lr", type=float, default=None, help="override the preset's peak LR")
    trial.add_argument("--out", default=None, help="write a JSON summary here (use runs/...)")
    trial.set_defaults(handler=_trial_run)

    corpus = sub.add_parser("corpus", help="build and inspect the general English corpus")
    corpus_sub = corpus.add_subparsers(dest="corpus_command", metavar="<action>", required=True)
    build = corpus_sub.add_parser("build", help="download, clean and shard (resumes, extends)")
    build.add_argument(
        "--source",
        action="append",
        choices=list(SOURCE_KINDS),
        help="build only this source (repeatable; default: all)",
    )
    status = corpus_sub.add_parser("status", help="show progress; never touches the network")
    status.add_argument("--json", action="store_true", help="print one JSON object")
    for action in (build, status):
        action.add_argument("--config", default="configs/corpus.yaml", help="corpus config file")
        action.set_defaults(handler=_corpus)

    dnd = sub.add_parser("dnd", help="build the D&D training documents from the canonical books")
    dnd_sub = dnd.add_subparsers(dest="dnd_command", metavar="<action>", required=True)
    dnd_build = dnd_sub.add_parser("build", help="entities → documents and hold-out sets (offline)")
    dnd_build.add_argument("--config", default="configs/dnd.yaml", help="D&D documents config")
    dnd_build.set_defaults(handler=_dnd)

    cosmere = sub.add_parser("cosmere", help="build the Cosmere training documents from the PDFs")
    cos_sub = cosmere.add_subparsers(dest="cosmere_command", metavar="<action>", required=True)
    cos_build = cos_sub.add_parser("build", help="PDFs → section documents and hold-out sets")
    cos_build.add_argument("--config", default="configs/cosmere.yaml", help="Cosmere config")
    cos_build.set_defaults(handler=_cosmere)

    qa = sub.add_parser("qa", help="question-and-answer pairs from the documents (local model)")
    qa_sub = qa.add_subparsers(dest="qa_command", metavar="<action>", required=True)
    qa_build = qa_sub.add_parser("build", help="templates + model pairs for every document")
    qa_pilot = qa_sub.add_parser("pilot", help="a small sample to read, with speed and estimate")
    qa_pilot.add_argument(
        "--sample", type=_positive_int, default=None, help="documents (default: the config's)"
    )
    for action in (qa_build, qa_pilot):
        action.add_argument("--config", default="configs/qa.yaml", help="Q&A config file")
        action.set_defaults(handler=_qa)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 2
    return args.handler(args)
