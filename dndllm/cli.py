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


def _fivetools(args: argparse.Namespace) -> int:
    from dndllm.fivetools import build, config, report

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


def _qa_partial(cfg, config: str) -> int:
    """Templates and stored replies only: no model, no traces (spec: Partial pairs)."""
    from dndllm.config_util import ConfigError
    from dndllm.documents import BuildError
    from dndllm.qa.build import PARTIAL_FILE, partial_pairs
    from dndllm.qa.report import format_partial

    try:
        result = partial_pairs(cfg, on_progress=_qa_progress)
    except (BuildError, ConfigError, FileNotFoundError) as exc:
        return _fail(str(exc), f"fix {config} or the document builds; no pairs were written")
    except OSError as exc:
        return _fail(f"{type(exc).__name__}: {exc}", "check disk space and permissions")
    print(format_partial(result, str(cfg.out_dir / PARTIAL_FILE)))
    return 0


def _qa(args: argparse.Namespace) -> int:
    from dndllm.config_util import ConfigError
    from dndllm.documents import BuildError
    from dndllm.qa import client as qa_client
    from dndllm.qa import tracing
    from dndllm.qa.config import load_config

    cfg = _load_config(load_config, args.config)
    if isinstance(cfg, int):
        return cfg
    if args.qa_command == "partial":
        return _qa_partial(cfg, args.config)
    tracing.set_up(cfg)
    model = qa_client.OllamaClient(
        cfg.ollama_url, cfg.model, keep_alive=cfg.keep_alive, seed=cfg.seed
    )
    try:
        if args.qa_command == "pilot":
            from dndllm.qa.pilot import PILOT_FILE, format_pilot, run_pilot

            result = run_pilot(cfg, model, sample=args.sample, source=args.source)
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


def _weights(value: str) -> tuple[float, ...]:
    from dndllm.tokenizer.config import MAX_DOMAIN_WEIGHT  # light: no tokenizers import

    try:
        weights = tuple(float(w) for w in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("comma-separated numbers, e.g. 0,0.1,0.25") from exc
    if not all(0 <= w <= MAX_DOMAIN_WEIGHT for w in weights):  # also rejects nan
        raise argparse.ArgumentTypeError(f"each weight must be from 0 to {MAX_DOMAIN_WEIGHT}")
    return weights


def _tokenizer(args: argparse.Namespace) -> int:
    from dndllm.tokenizer.config import load_config
    from dndllm.tokenizer.inputs import InputError
    from dndllm.tokenizer.report import compare_weights, format_report
    from dndllm.tokenizer.train import TokenizerInUseError, train_tokenizer

    cfg = _load_config(load_config, args.config)
    if isinstance(cfg, int):
        return cfg
    untouched = "the current tokenizer is untouched"
    try:
        if args.tokenizer_command == "report":
            report = compare_weights(cfg, args.weights, args.sample_chars)
            print(json.dumps(report) if args.json else format_report(report))
            return 0
        print(f"dndllm tokenizer train → {cfg.tokenizer_dir} ({cfg.sample_chars:,} characters)")
        meta = train_tokenizer(cfg, force=args.force)
    except InputError as exc:
        return _fail(str(exc), "nothing was changed")
    except TokenizerInUseError as exc:
        return _fail(str(exc), untouched)
    except KeyboardInterrupt:
        print(f"interrupted: {untouched}")
        return 130
    sizes = ", ".join(f"{s} {n:,}" for s, n in meta["sample_chars"].items())
    print(f"  vocabulary {meta['vocab_size']:,}, {meta['seconds']:.0f}s")
    print(f"  sample characters: {sizes}")
    print(f"  fingerprint {meta['fingerprint'][:16]}")
    return 0


def _tokens(args: argparse.Namespace) -> int:
    from dndllm.tokenizer.config import load_config
    from dndllm.tokenizer.inputs import InputError
    from dndllm.tokens.build import (
        MissingTokenizerError,
        TokensError,
        token_status,
        tokenize_all,
    )
    from dndllm.tokens.report import format_file, format_status

    cfg = _load_config(load_config, args.config)
    if isinstance(cfg, int):
        return cfg
    if args.tokens_command == "status":
        status = token_status(cfg)
        print(json.dumps(status) if args.json else format_status(status))
        return 0
    unknown = [s for s in args.source or () if s not in cfg.sources]
    if unknown:
        return _fail(f"unknown source(s): {', '.join(unknown)}", f"known: {', '.join(cfg.sources)}")
    print(f"dndllm tokens build → {cfg.tokens_dir}")
    # --retokenize wipes again on every run, so resuming one means dropping the flag.
    resume = "re-run `dndllm tokens build` without --retokenize to resume (finished files are kept)"
    try:
        tokenize_all(
            cfg,
            sources=tuple(args.source) if args.source else None,
            retokenize=args.retokenize,
            on_file=lambda result: print(format_file(result), flush=True),
        )
    except MissingTokenizerError as exc:
        return _fail(str(exc), "nothing was written")
    except (InputError, TokensError) as exc:
        return _fail(str(exc), "finished files are untouched")
    except KeyboardInterrupt:
        print(f"interrupted: {resume}")
        return 130
    print(format_status(token_status(cfg)))
    return 0


def _ollama_load(args: argparse.Namespace) -> int:
    """Load a checkpoint into Ollama for chat (spec language-model: Chat in Ollama)."""
    from dndllm.model.chat import load_into_ollama
    from dndllm.model.export import ExportError
    from dndllm.model.ollama_check import OllamaError, OllamaServer
    from dndllm.training.config import TrainingError

    try:
        gguf = load_into_ollama(
            OllamaServer(args.url),
            args.checkpoint,
            args.config,
            args.name,
            args.system,
            replace=args.replace,
        )
    except (TrainingError, ExportError) as exc:
        return _fail(str(exc), "nothing was sent to Ollama")
    except OllamaError as exc:
        return _fail(str(exc), "check that Ollama runs and that --url is its address")
    print(f"loaded {args.checkpoint} into Ollama as {args.name} (file {gguf})")
    print(f"chat: ollama run {args.name}   (change the edition with /set system D&D 5e 2014)")
    return 0


def _model(args: argparse.Namespace) -> int:
    import tempfile

    from dndllm.model.export import ExportError
    from dndllm.model.ollama_check import (
        OllamaError,
        OllamaServer,
        check_name_free,
        prepare,
        run_check,
    )
    from dndllm.tokenizer.train import TOKENIZER_FILE

    tokenizer_dir = Path(args.tokenizer)
    if not (tokenizer_dir / TOKENIZER_FILE).is_file():
        return _fail(f"no tokenizer in {tokenizer_dir}", "run `dndllm tokenizer train` first")
    print(f"dndllm model ollama-check → {args.url} (trains a tiny model first, under a minute)")
    server = OllamaServer(args.url)
    try:
        check_name_free(server)  # before spending time on training
        with tempfile.TemporaryDirectory() as folder:
            gguf_file = Path(folder) / "model.gguf"
            cases = prepare(tokenizer_dir, gguf_file)
            problems = run_check(server, gguf_file, cases)
    except ExportError as exc:
        return _fail(str(exc), "nothing was sent to Ollama")
    except OllamaError as exc:
        return _fail(str(exc), "check that Ollama runs and that --url is its address")
    for problem in problems:
        print(f"  {problem}")
    if problems:
        return _fail(
            f"replies or token ids differ for {len(problems)} of {len(cases)} prompts",
            "the export or the model layout does not match what Ollama runs",
        )
    print(f"  PASS: same replies and token ids for all {len(cases)} prompts")
    return 0


def _quiz(args: argparse.Namespace) -> int:
    """Score a checkpoint (spec model-quiz)."""
    import torch

    from dndllm.quiz.config import load_config
    from dndllm.quiz.questions import QuizError
    from dndllm.quiz.run import run_quiz

    cfg = _load_config(load_config, args.quiz_config)
    if isinstance(cfg, int):
        return cfg
    if args.device == "cuda" and not torch.cuda.is_available():
        print(f"FAIL  {NO_GPU_HINT}")
        return 1
    try:
        run_quiz(args.checkpoint, args.config, cfg, device=args.device, say=print, limit=args.limit)
    except torch.OutOfMemoryError:
        return _fail("the GPU ran out of memory", "close what uses the GPU, or use --device cpu")
    except QuizError as exc:
        return _fail(str(exc), "nothing was scored")
    except KeyboardInterrupt:
        return _fail("stopped", "nothing was saved; run it again")
    return 0


def _toolchat_relay(args: argparse.Namespace) -> int:
    """Record what the app and Ollama say to each other (spec tool-chat: Recording relay)."""
    from dndllm.toolchat.relay import make_relay

    host, _, port = args.listen.rpartition(":")
    if not host or not port.isdigit():
        return _fail(f"--listen must be ADDRESS:PORT, got {args.listen!r}", "nothing was started")
    try:
        relay = make_relay(host, int(port), args.to, args.out)
    except (OSError, ValueError) as exc:
        return _fail(str(exc), "is the port free, and the address one of this machine?")
    print(f"relay: {args.listen} → {args.to}, chat calls recorded in {args.out}; Ctrl-C stops it")
    try:
        relay.serve_forever()
    except KeyboardInterrupt:
        print("relay stopped")
    finally:
        relay.server_close()
    return 0


def _toolchat_data(args: argparse.Namespace) -> int:
    """Write the question batches, or build the conversations from what was recorded."""
    from dndllm.toolchat.build import BuildError, build
    from dndllm.toolchat.config import load_config
    from dndllm.toolchat.questions import QuestionsError, write_questions

    cfg = _load_config(load_config, args.config)
    if isinstance(cfg, int):
        return cfg
    work = write_questions if args.toolchat_command == "questions" else build
    try:
        work(cfg, say=print)
    except (QuestionsError, BuildError, OSError) as exc:
        return _fail(str(exc), "files already there are untouched")
    return 0


def _toolchat_check(args: argparse.Namespace) -> int:
    """Score a checkpoint's tool calls and answers (spec tool-chat: Held-out tool check)."""
    import torch

    from dndllm.toolchat.check import run_check
    from dndllm.training.config import TrainingError

    if args.device == "cuda" and not torch.cuda.is_available():
        print(f"FAIL  {NO_GPU_HINT}")
        return 1
    try:
        run_check(args.checkpoint, args.config, device=args.device, say=print)
    except torch.OutOfMemoryError:
        return _fail("the GPU ran out of memory", "close what uses the GPU, or use --device cpu")
    except TrainingError as exc:
        return _fail(str(exc), "nothing was scored")
    except KeyboardInterrupt:
        return _fail("stopped", "nothing was saved; run it again")
    return 0


def _train(args: argparse.Namespace) -> int:
    import torch

    from dndllm.config_util import ConfigError
    from dndllm.tokens.build import TokensError
    from dndllm.training.config import TrainingError, load_config
    from dndllm.training.loop import train

    cfg = _load_config(load_config, args.config)
    if isinstance(cfg, int):
        return cfg
    if args.device == "cuda" and not torch.cuda.is_available():
        print(f"FAIL  {NO_GPU_HINT}")
        return 1
    print(f"dndllm train → {cfg.run_dir} ({cfg.total_steps:,} steps; Ctrl-C saves and stops)")
    use_compile = args.device == "cuda" if args.compile is None else args.compile
    try:
        result = train(cfg, args.device, use_compile, args.stop_at)
    except torch.OutOfMemoryError:
        return _fail("the GPU ran out of memory", f"lower batch_size in {args.config}")
    except (TrainingError, TokensError, ConfigError, OSError) as exc:
        return _fail(str(exc), "checkpoints already saved are kept")
    except KeyboardInterrupt:
        return _fail("stopped without saving", "run the same command to continue")
    if result["finished"]:
        print("finished")
    else:
        print(f"stopped at step {result['step']:,}; run the same command to continue")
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

    five = sub.add_parser("5etools", help="build D&D documents from 5etools books and adventures")
    five_sub = five.add_subparsers(dest="fivetools_command", metavar="<action>", required=True)
    five_build = five_sub.add_parser("build", help="every mapped book and adventure → documents")
    five_build.add_argument("--config", default="configs/5etools.yaml", help="5etools config")
    five_build.set_defaults(handler=_fivetools)

    from dndllm.qa.config import INPUTS

    qa = sub.add_parser("qa", help="question-and-answer pairs from the documents (local model)")
    qa_sub = qa.add_subparsers(dest="qa_command", metavar="<action>", required=True)
    qa_build = qa_sub.add_parser("build", help="templates + model pairs for every document")
    qa_pilot = qa_sub.add_parser("pilot", help="a small sample to read, with speed and estimate")
    qa_partial = qa_sub.add_parser(
        "partial", help="training pairs available now: templates + stored replies, no model"
    )
    qa_pilot.add_argument(
        "--sample", type=_positive_int, default=None, help="documents (default: the config's)"
    )
    qa_pilot.add_argument(
        "--source",
        choices=INPUTS,
        default=None,
        help="sample this input only (5etools: 3/5 adventures); default: every input",
    )
    for action in (qa_build, qa_pilot, qa_partial):
        action.add_argument("--config", default="configs/qa.yaml", help="Q&A config file")
        action.set_defaults(handler=_qa)

    tok = sub.add_parser("tokenizer", help="train our tokenizer and compare domain weights")
    tok_sub = tok.add_subparsers(dest="tokenizer_command", metavar="<action>", required=True)
    tok_train = tok_sub.add_parser("train", help="train on the configured sample and save it")
    tok_train.add_argument(
        "--force", action="store_true", help="replace a tokenizer that token files were made with"
    )
    tok_report = tok_sub.add_parser("report", help="compare domain weights on the validation sets")
    tok_report.add_argument(
        "--weights", type=_weights, default=None, help="e.g. 0,0.1,0.25 (default: the config's)"
    )
    tok_report.add_argument(
        "--sample-chars", type=_positive_int, default=None, help="smaller sample for a quick look"
    )
    tok_report.add_argument("--json", action="store_true", help="print one JSON object")
    for action in (tok_train, tok_report):
        action.add_argument("--config", default="configs/tokenizer.yaml", help="tokenizer config")
        action.set_defaults(handler=_tokenizer)

    tokens = sub.add_parser("tokens", help="turn every document into uint16 token files")
    tokens_sub = tokens.add_subparsers(dest="tokens_command", metavar="<action>", required=True)
    tokens_build = tokens_sub.add_parser("build", help="tokenize every source (resumes, extends)")
    tokens_build.add_argument(
        "--source", action="append", help="tokenize only this source (repeatable; default: all)"
    )
    tokens_build.add_argument(
        "--retokenize",
        action="store_true",
        help="delete a source's token files first, then redo them (resume one without this flag)",
    )
    tokens_status = tokens_sub.add_parser("status", help="exact documents and tokens per source")
    tokens_status.add_argument("--json", action="store_true", help="print one JSON object")
    for action in (tokens_build, tokens_status):
        action.add_argument("--config", default="configs/tokenizer.yaml", help="tokenizer config")
        action.set_defaults(handler=_tokens)

    model = sub.add_parser("model", help="our model in Ollama: check it, load it to chat")
    model_sub = model.add_subparsers(dest="model_command", metavar="<action>", required=True)
    check = model_sub.add_parser(
        "ollama-check", help="prove that Ollama runs our exported model as we do"
    )
    check.add_argument("--url", required=True, help="Ollama's address, http://<host>:11434")
    check.add_argument("--tokenizer", default="data/tokenizer", help="tokenizer folder")
    check.set_defaults(handler=_model)

    load = model_sub.add_parser("ollama-load", help="load a checkpoint into Ollama to chat with it")
    load.add_argument("checkpoint", help="a checkpoint, runs/<run>/checkpoints/step-*.pt")
    load.add_argument("--config", required=True, help="the training config of its run")
    load.add_argument("--url", required=True, help="Ollama's address, http://<host>:11434")
    load.add_argument("--name", default="dndllm", help="the Ollama model name")
    load.add_argument("--system", default="D&D 5e 2024", help="the default system line")
    load.add_argument("--replace", action="store_true", help="replace a model of that name")
    load.set_defaults(handler=_ollama_load)

    quiz = sub.add_parser("quiz", help="score a checkpoint on questions it never trained on")
    quiz.add_argument("checkpoint", help="a checkpoint, runs/<run>/checkpoints/step-*.pt")
    quiz.add_argument("--config", required=True, help="the training config of its run")
    quiz.add_argument("--quiz-config", default="configs/quiz.yaml", help="the quiz config")
    quiz.add_argument("--limit", type=_positive_int, default=None, help="a sample of N quiz pairs")
    quiz.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    quiz.set_defaults(handler=_quiz)

    chat = sub.add_parser("toolchat", help="tool conversations: record, build, check")
    chat_sub = chat.add_subparsers(dest="toolchat_command", metavar="<action>", required=True)
    relay = chat_sub.add_parser("relay", help="pass the app's calls to Ollama and record them")
    relay.add_argument("--to", required=True, help="Ollama's address, http://<host>:11434")
    relay.add_argument(
        "--listen", default="172.17.0.1:11435", help="where containers reach it (Docker's bridge)"
    )
    relay.add_argument("--out", default="data/toolchat/raw", help="folder of the recordings")
    relay.set_defaults(handler=_toolchat_relay)
    for name, what in (
        ("questions", "write the question batches"),
        ("build", "recordings and reports → training conversations"),
    ):
        action = chat_sub.add_parser(name, help=what)
        action.add_argument("--config", default="configs/toolchat/questions.yaml")
        action.set_defaults(handler=_toolchat_data)
    chat_check = chat_sub.add_parser("check", help="score a checkpoint's tool calls and answers")
    chat_check.add_argument("checkpoint", help="a checkpoint, runs/<run>/checkpoints/step-*.pt")
    chat_check.add_argument("--config", required=True, help="the training config of its run")
    chat_check.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    chat_check.set_defaults(handler=_toolchat_check)

    train = sub.add_parser("train", help="train the model, or continue a stopped run")
    train.add_argument("--config", required=True, help="training config (configs/train/*.yaml)")
    train.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    train.add_argument(
        "--compile",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="use torch.compile (default: on for cuda)",
    )
    train.add_argument(
        "--stop-at", type=_positive_int, default=None, help="save and stop after this step"
    )
    train.set_defaults(handler=_train)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 2
    return args.handler(args)
