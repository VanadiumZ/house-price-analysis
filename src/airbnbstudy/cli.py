"""Entrypoints for local research, reporting and review validation."""

import argparse
import json
from pathlib import Path

from .audit import audit_city
from .config import DEFAULT_REPO_ROOT, load_analysis, load_cities, source_path
from .ingest import download_source


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="airbnbstudy", description="Reproducible Airbnb study")
    parser.add_argument("--root", type=Path, default=DEFAULT_REPO_ROOT, help="Repository root")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="Check local official-file presence")
    commands.add_parser("select-cities", help="Generate an E0 worksheet for city approval")

    download = commands.add_parser("download", help="One-time download from the official manifest")
    download.add_argument("--city", required=True)
    download.add_argument("--kind", required=True, choices=["listings", "reviews"])
    download.add_argument("--timeout", type=int, default=60, help="Socket timeout seconds (1..3600)")
    download.add_argument("--confirm", action="store_true", help="Explicitly opt into network download")

    audit = commands.add_parser("audit", help="Audit local sources only")
    cities = audit.add_mutually_exclusive_group(required=True)
    cities.add_argument("--city")
    cities.add_argument("--all-core", action="store_true")
    audit.add_argument("--review-language", action="store_true", help="Audit review languages locally")

    study = commands.add_parser("run", help="Analyze frozen, audited local inputs")
    study.add_argument("--city", action="append", help="Limit to specified approved cities")
    study.add_argument("--with-reviews", action="store_true", help="Build private review tables")
    study.add_argument("--ml", action="store_true", help="Run host-disjoint ML")
    study.add_argument("--quantile", action="store_true", help="Run descriptive price quantiles")
    study.add_argument("--choice", action="store_true", help="Run Pareto and weight scenarios")
    study.add_argument("--synthetic", action="store_true", help="Mark a synthetic fixture run")

    qa = commands.add_parser("qa", help="Check artifact and input hashes and report privacy")
    qa.add_argument("--run-id", required=True)
    qa.add_argument("--recompute", action="store_true", help="Rebuild in scratch and compare all hashes")
    for command, help_text in (
        ("nlp-prepare", "Create private blinded annotation sheets and aggregate language counts"),
        ("nlp-evaluate", "Evaluate reconciled labels and estimate qualifying topics"),
    ):
        entry = commands.add_parser(command, help=help_text)
        entry.add_argument("--run-id", required=True)
        entry.add_argument("--city", required=True)
        entry.add_argument("--key-file", type=Path, required=True)
        if command == "nlp-evaluate":
            for name in ("--labels", "--coder-a", "--coder-b"):
                entry.add_argument(name, type=Path, required=True)
            entry.add_argument("--annotation-source", choices=("human", "ai_assisted"), default="human")
            entry.add_argument("--language-workers", type=int, default=1)
        else:
            entry.add_argument("--vader-lexicon", type=Path, help="Optional local VADER resource")
    return parser


def _execute(args, root: Path):
    command = args.command
    if command == "doctor":
        output = []
        for city, meta in load_cities(root).items():
            statuses = [f"{kind}={'cached' if source_path(root, city, kind).is_file() else 'missing'}"
                        for kind in ("listings", "reviews")]
            output.append(f"{city:12s} {meta['snapshot_date']} {' '.join(statuses)}")
        return "\n".join(output)
    if command == "download":
        data = download_source(args.city, args.kind, root=root, confirm=args.confirm, timeout=args.timeout)
        return json.dumps(data, ensure_ascii=False, indent=2)
    if command == "audit" and not args.all_core:
        quality, summary = audit_city(args.city, root=root, review_language=args.review_language)
        return f"E0 local-source audit completed: {quality}\nSummary: {summary}"
    if command.startswith("nlp-"):
        from .nlp import evaluate, prepare
        from .pipeline import verify_run

        verify_run(root, args.run_id)
        current = load_analysis(root)
        manifest = json.loads((root / "data/processed" / args.run_id / "run_manifest.json").read_text())
        from .ingest import file_sha256

        if manifest["config_sha256"]["analysis.yml"] != file_sha256(root / "config/analysis.yml"):
            raise ValueError("The current analysis config differs from the private run config")
        parameters = (root, args.run_id, args.city, args.key_file, current)
        if command == "nlp-prepare":
            return prepare(*parameters, args.vader_lexicon)
        return evaluate(*parameters, args.labels, args.coder_a, args.coder_b,
                        annotation_source=args.annotation_source, language_workers=args.language_workers)

    from .pipeline import audit_core, run_study, select_cities, verify_run

    if command == "audit":
        return "\n".join(map(str, dict.fromkeys(audit_core(root, review_language=args.review_language))))
    if command == "select-cities":
        return select_cities(root)
    if command == "qa":
        return verify_run(root, args.run_id, recompute=args.recompute)
    return run_study(root, args.city, reviews=args.with_reviews, ml=args.ml, choice=args.choice,
                     synthetic=args.synthetic, quantile=args.quantile)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        print(_execute(args, args.root.resolve()))
        return 0
    except (ValueError, OSError, RuntimeError, KeyError, ImportError) as error:
        parser.exit(2, f"{args.command} blocked: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
