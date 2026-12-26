"""Logic optimization for oracles: cube covers (TopoSpine-backed, optional) and ESOP forms."""

from .cubecover import CoverResult, minimize, topospine_info
from .oracle import METHODS, phase_oracle

__all__ = ["CoverResult", "METHODS", "minimize", "phase_oracle", "topospine_info"]
