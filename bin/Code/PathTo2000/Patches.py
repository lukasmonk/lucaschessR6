from __future__ import annotations

from Code.PathTo2000 import Endgames

PATHTO2000_VERSION = "1"


def _numeric_version(version) -> tuple[int, ...]:
    try:
        parts = [int(part) for part in str(version).split(".")]
        while len(parts) > 1 and parts[-1] == 0:
            parts.pop()
        return tuple(parts)
    except (TypeError, ValueError):
        return (0,)


def _patch_endings(campaign) -> bool:
    from Code.PathTo2000.Campaign import TASK_TYPE_ENDING

    pending = [
        task
        for task in campaign.tasks.values()
        if task.task_type == TASK_TYPE_ENDING and not task.solved
    ]
    if not pending:
        return False

    available = Endgames.available_fens_for_level(campaign.level_index)
    try:
        pending_are_available = all(
            Endgames.canonical_fen(task.metadata.get("fen", "")) in available for task in pending
        )
    except (TypeError, ValueError):
        pending_are_available = False
    if pending_are_available:
        return False

    selected = Endgames.select_for_level(campaign.level_index, campaign.seed)
    if not selected:
        return False
    for index, task in enumerate(pending):
        spec = selected[index % len(selected)]
        task.metadata = {**spec, "play_order": task.metadata.get("play_order")}
    return True


PATCHES = {
    "1": _patch_endings,
}


def apply_campaign_patches(campaign) -> bool:
    saved_version = getattr(campaign, "pathto2000_version", None)
    if saved_version == PATHTO2000_VERSION:
        return False

    changed = False
    saved_numeric = _numeric_version(saved_version)
    for version in sorted(PATCHES, key=_numeric_version):
        if _numeric_version(version) > saved_numeric:
            changed = bool(PATCHES[version](campaign)) or changed

    campaign.pathto2000_version = PATHTO2000_VERSION
    return changed
