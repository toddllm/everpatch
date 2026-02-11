#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from everpatch.engine import apply_queue, detect_queue
from everpatch.models import QueueSummary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="everpatch",
        description="Apply and verify structural patch queues against any repository.",
    )
    subparsers = parser.add_subparsers(dest="command")

    apply_parser = subparsers.add_parser("apply", help="apply missing patches")
    apply_parser.add_argument(
        "--repo-root",
        default=".",
        help="target repository root (default: current directory)",
    )
    apply_parser.add_argument(
        "--patch-root",
        default="patches",
        help="patch root directory containing patch packs (default: ./patches)",
    )
    apply_parser.add_argument("--dry-run", action="store_true", help="detect only")
    apply_parser.add_argument(
        "--skip-verify",
        action="store_true",
        help="skip verify() / verify.sh execution",
    )
    apply_parser.add_argument(
        "--json",
        action="store_true",
        help="print machine-readable JSON output",
    )

    detect_parser = subparsers.add_parser("detect", help="detect patch state only")
    detect_parser.add_argument(
        "--repo-root",
        default=".",
        help="target repository root (default: current directory)",
    )
    detect_parser.add_argument(
        "--patch-root",
        default="patches",
        help="patch root directory containing patch packs (default: ./patches)",
    )
    detect_parser.add_argument(
        "--json",
        action="store_true",
        help="print machine-readable JSON output",
    )

    return parser


def _print_apply_summary(summary: QueueSummary, *, dry_run: bool) -> None:
    for patch in summary.patches:
        print(f"[PATCH] {patch.patch_id} - {patch.patch_name}")
        if patch.status == "skipped":
            print("  SKIP: already applied or no file changes produced")
        elif patch.status == "dry-run":
            print("  DRY-RUN: would apply")
        else:
            changes = patch.apply.get("changes", [])
            joined = ", ".join(changes) if changes else "updated"
            print(f"  APPLY: {joined}")

        if patch.verify:
            message = patch.verify.get("message", "")
            print(f"  VERIFY: {message}")

    print(
        f"Summary: applied={summary.applied} skipped={summary.skipped} "
        f"verified={summary.verified} dry_run={dry_run}"
    )


def _print_detect_summary(summary: QueueSummary) -> None:
    for patch in summary.patches:
        state = patch.status
        print(f"[PATCH] {patch.patch_id} - {patch.patch_name}: {state}")
    print(
        f"Summary: missing={summary.applied} present={summary.skipped} total={len(summary.patches)}"
    )


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0].startswith("-"):
        argv = ["apply", *argv]

    parser = _build_parser()
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    patch_root = Path(args.patch_root).resolve()

    if args.command == "detect":
        summary = detect_queue(repo_root=repo_root, patch_root=patch_root)
        if args.json:
            print(json.dumps(summary.to_dict(), indent=2, sort_keys=True))
        else:
            _print_detect_summary(summary)
        return 0

    if args.command == "apply":
        summary = apply_queue(
            repo_root=repo_root,
            patch_root=patch_root,
            dry_run=bool(args.dry_run),
            skip_verify=bool(args.skip_verify),
        )
        if args.json:
            print(json.dumps(summary.to_dict(), indent=2, sort_keys=True))
        else:
            _print_apply_summary(summary, dry_run=bool(args.dry_run))
        return 0

    parser.print_help()
    return 2
