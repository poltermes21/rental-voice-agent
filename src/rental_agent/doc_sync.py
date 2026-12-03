"""Decide what to do with each document when syncing the docs folder with the database."""
import hashlib
from dataclasses import dataclass, field


@dataclass
class SyncPlan:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)


def content_hash(model: str, contents: list[str]) -> str:
    """Hash of what gets embedded, so loader, chunker or model changes also trigger a reload."""
    return hashlib.sha256("\x00".join([model, *contents]).encode("utf-8")).hexdigest()


def plan_sync(current: dict[str, str | None], stored: dict[str, str]) -> SyncPlan:
    """current: doc name -> hash (None if it could not be read); stored: doc name -> hash in the DB.

    A failed document keeps its stored chunks; only documents missing from the folder are removed.
    """
    plan = SyncPlan()
    for name, digest in sorted(current.items()):
        if digest is None:
            plan.failed.append(name)
        elif name not in stored:
            plan.added.append(name)
        elif stored[name] != digest:
            plan.updated.append(name)
        else:
            plan.unchanged.append(name)
    plan.removed = sorted(set(stored) - set(current))
    return plan
