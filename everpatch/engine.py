from __future__ import annotations

import importlib.util
import inspect
import json
import os
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any, Callable

from everpatch.models import PatchContext, PatchExecution, QueueSummary


def discover_patch_dirs(patch_root: Path) -> list[Path]:
    if not patch_root.exists():
        return []
    if patch_root.is_file():
        raise ValueError(f"patch_root must be a directory: {patch_root}")
    if (patch_root / "patch.py").exists():
        return [patch_root]

    direct = sorted(
        entry
        for entry in patch_root.iterdir()
        if entry.is_dir() and (entry / "patch.py").exists()
    )
    if direct:
        return direct

    recursive = sorted(
        {path.parent for path in patch_root.rglob("patch.py")},
        key=lambda path: str(path.relative_to(patch_root)),
    )
    return recursive


def load_patch_module(patch_dir: Path) -> ModuleType:
    patch_file = patch_dir / "patch.py"
    if not patch_file.exists():
        raise FileNotFoundError(f"missing patch.py in {patch_dir}")

    module_name = "everpatch_patch_" + "_".join(patch_dir.parts[-4:])
    spec = importlib.util.spec_from_file_location(module_name, patch_file)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load module from {patch_file}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_patch_metadata(patch_dir: Path) -> dict[str, Any]:
    metadata_file = patch_dir / "patch.json"
    if not metadata_file.exists():
        return {}
    with metadata_file.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _invoke_legacy_aware(
    fn: Callable[..., Any],
    ctx: PatchContext,
    *,
    dry_run: bool | None = None,
) -> Any:
    parameters = list(inspect.signature(fn).parameters.values())
    supports_dry_run = any(param.name == "dry_run" for param in parameters)

    if dry_run is None:
        try:
            return fn(ctx)
        except TypeError:
            return fn(ctx.repo_root)

    if supports_dry_run:
        try:
            return fn(ctx, dry_run=dry_run)
        except TypeError:
            return fn(ctx.repo_root, dry_run=dry_run)
    try:
        return fn(ctx)
    except TypeError:
        return fn(ctx.repo_root)


def _run_verify_script(ctx: PatchContext, patch_id: str) -> tuple[bool, str]:
    verify_script = ctx.patch_dir / "verify.sh"
    if not verify_script.exists():
        return True, "no verifier"

    env = os.environ.copy()
    env.update(
        {
            "EVERPATCH_REPO_ROOT": str(ctx.repo_root),
            "EVERPATCH_PATCH_ROOT": str(ctx.patch_root),
            "EVERPATCH_PATCH_DIR": str(ctx.patch_dir),
            "EVERPATCH_PATCH_ID": patch_id,
        }
    )
    completed = subprocess.run(
        ["bash", str(verify_script)],
        cwd=ctx.repo_root,
        env=env,
        check=False,
    )
    if completed.returncode != 0:
        return False, f"{verify_script} exited {completed.returncode}"
    return True, f"{verify_script} passed"


def detect_queue(repo_root: Path, patch_root: Path) -> QueueSummary:
    patch_dirs = discover_patch_dirs(patch_root)
    results: list[PatchExecution] = []
    applied = 0
    skipped = 0

    for patch_dir in patch_dirs:
        metadata = load_patch_metadata(patch_dir)
        module = load_patch_module(patch_dir)
        patch_id = str(getattr(module, "PATCH_ID", metadata.get("id", patch_dir.name)))
        patch_name = str(metadata.get("name", patch_dir.name))
        ctx = PatchContext(
            repo_root=repo_root,
            patch_root=patch_root,
            patch_dir=patch_dir,
            metadata=metadata,
        )
        detect_result = _invoke_legacy_aware(module.detect, ctx)
        is_applied = bool(detect_result.get("applied", False))
        if is_applied:
            skipped += 1
            status = "applied"
        else:
            applied += 1
            status = "missing"
        results.append(
            PatchExecution(
                patch_id=patch_id,
                patch_name=patch_name,
                patch_dir=str(patch_dir),
                status=status,
                detect=detect_result,
            )
        )

    return QueueSummary(
        repo_root=str(repo_root),
        patch_root=str(patch_root),
        mode="detect",
        applied=applied,
        skipped=skipped,
        verified=0,
        patches=results,
    )


def apply_queue(
    repo_root: Path,
    patch_root: Path,
    *,
    dry_run: bool = False,
    skip_verify: bool = False,
) -> QueueSummary:
    patch_dirs = discover_patch_dirs(patch_root)
    results: list[PatchExecution] = []
    applied_count = 0
    skipped_count = 0
    verified_count = 0

    for patch_dir in patch_dirs:
        metadata = load_patch_metadata(patch_dir)
        module = load_patch_module(patch_dir)
        patch_id = str(getattr(module, "PATCH_ID", metadata.get("id", patch_dir.name)))
        patch_name = str(metadata.get("name", patch_dir.name))
        ctx = PatchContext(
            repo_root=repo_root,
            patch_root=patch_root,
            patch_dir=patch_dir,
            metadata=metadata,
        )

        detect_result = _invoke_legacy_aware(module.detect, ctx)
        is_applied = bool(detect_result.get("applied", False))
        execution = PatchExecution(
            patch_id=patch_id,
            patch_name=patch_name,
            patch_dir=str(patch_dir),
            status="skipped",
            detect=detect_result,
        )

        if is_applied:
            skipped_count += 1
            execution.status = "skipped"
        else:
            if dry_run:
                execution.status = "dry-run"
            else:
                apply_result = _invoke_legacy_aware(module.apply, ctx, dry_run=False)
                execution.apply = apply_result if isinstance(apply_result, dict) else {}
                changed = bool(execution.apply.get("changed", False))
                if changed:
                    applied_count += 1
                    execution.status = "applied"
                else:
                    skipped_count += 1
                    execution.status = "skipped"

                post_detect = _invoke_legacy_aware(module.detect, ctx)
                execution.detect = post_detect
                if not bool(post_detect.get("applied", False)):
                    raise RuntimeError(
                        f"{patch_id}: post-apply detect indicates patch is incomplete"
                    )

        if dry_run or skip_verify:
            results.append(execution)
            continue

        verify_ok = True
        verify_message = "no verifier"
        if hasattr(module, "verify"):
            verify_result = _invoke_legacy_aware(module.verify, ctx)
            if isinstance(verify_result, tuple):
                verify_ok = bool(verify_result[0])
                verify_message = str(verify_result[1]) if len(verify_result) > 1 else ""
            else:
                verify_ok = bool(verify_result)
                verify_message = "module verify"
        else:
            verify_ok, verify_message = _run_verify_script(ctx, patch_id)

        execution.verify = {"ok": verify_ok, "message": verify_message}
        if not verify_ok:
            raise RuntimeError(f"{patch_id}: verify failed: {verify_message}")
        verified_count += 1
        results.append(execution)

    return QueueSummary(
        repo_root=str(repo_root),
        patch_root=str(patch_root),
        mode="apply",
        applied=applied_count,
        skipped=skipped_count,
        verified=verified_count,
        patches=results,
    )
