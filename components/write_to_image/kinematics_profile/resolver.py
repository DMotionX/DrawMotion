"""
Single-source algorithm resolver and synchronizer for WriteToImageModel.
Eliminates silent shadowing between `writing_algorithm` and `algorithm_style`.
"""

from typing import Any, Optional

DEFAULT_WRITING_ALGORITHM = "realistic_hybrid"


def _normalize_id(val: Any) -> Optional[str]:
    if not isinstance(val, str):
        return None
    cleaned = val.strip()
    return cleaned if cleaned else None


def resolve_writing_algorithm(model: Any, fallback: Optional[str] = None) -> str:
    """
    Resolves the active writing algorithm for a WriteToImageModel cleanly.

    Prevents legacy default `writing_algorithm='realistic_hybrid'` from silently
    shadowing user selections stored in `algorithm_style` (and vice versa).
    Synchronizes both attributes and tracks `_synced_writing_algorithm` so any
    subsequent mutation on either field is detected deterministically.
    """
    default_algo = _normalize_id(fallback) or DEFAULT_WRITING_ALGORITHM
    if model is None:
        return default_algo

    algo_style = _normalize_id(getattr(model, "algorithm_style", None))
    writing_algo = _normalize_id(getattr(model, "writing_algorithm", None))
    last_synced = _normalize_id(getattr(model, "_synced_writing_algorithm", None))

    if last_synced is not None:
        style_changed = algo_style is not None and algo_style != last_synced
        writing_changed = writing_algo is not None and writing_algo != last_synced
        if style_changed and not writing_changed:
            chosen = algo_style
        elif writing_changed and not style_changed:
            chosen = writing_algo
        elif style_changed:
            chosen = algo_style
        else:
            chosen = algo_style or writing_algo or default_algo
    else:
        # Un-synced model (e.g. freshly deserialized or created with one field overridden)
        if algo_style and writing_algo:
            if algo_style != writing_algo:
                # Prefer whichever differs from the default; if both differ, prefer UI `algorithm_style`
                if algo_style != DEFAULT_WRITING_ALGORITHM:
                    chosen = algo_style
                else:
                    chosen = writing_algo
            else:
                chosen = algo_style
        else:
            chosen = algo_style or writing_algo or default_algo

    sync_writing_algorithm(model, chosen)
    return chosen


def sync_writing_algorithm(model: Any, algorithm_id: str) -> str:
    """
    Explicitly synchronizes `algorithm_style`, `writing_algorithm`, and internal tracking
    on a WriteToImageModel instance.
    """
    chosen = _normalize_id(algorithm_id) or DEFAULT_WRITING_ALGORITHM
    if model is not None:
        if hasattr(model, "algorithm_style"):
            model.algorithm_style = chosen
        if hasattr(model, "writing_algorithm"):
            model.writing_algorithm = chosen
        setattr(model, "_synced_writing_algorithm", chosen)
    return chosen
