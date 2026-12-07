"""
Render Quality Package for DrawMotion Text Writing Engine.
Provides isolated area-filtered mipmap pyramids and soft anti-aliased reveal masks
without touching the whiteboard Drawing Engine or core graphics items.
"""

from .mipmap_cache import TextDisplayPyramid, build_feathered_reveal_mask

__all__ = ["TextDisplayPyramid", "build_feathered_reveal_mask"]
