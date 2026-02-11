from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class PatchContext:
    repo_root: Path
    patch_root: Path
    patch_dir: Path
    metadata: dict[str, Any]


@dataclass
class PatchExecution:
    patch_id: str
    patch_name: str
    patch_dir: str
    status: str
    detect: dict[str, Any] = field(default_factory=dict)
    apply: dict[str, Any] = field(default_factory=dict)
    verify: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "patch_id": self.patch_id,
            "patch_name": self.patch_name,
            "patch_dir": self.patch_dir,
            "status": self.status,
            "detect": self.detect,
            "apply": self.apply,
            "verify": self.verify,
        }


@dataclass
class QueueSummary:
    repo_root: str
    patch_root: str
    mode: str
    applied: int
    skipped: int
    verified: int
    patches: list[PatchExecution]

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo_root": self.repo_root,
            "patch_root": self.patch_root,
            "mode": self.mode,
            "applied": self.applied,
            "skipped": self.skipped,
            "verified": self.verified,
            "patches": [patch.to_dict() for patch in self.patches],
        }
