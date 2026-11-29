"""Compatibility import for eggfuse.ripsat.viz."""

import sys

from eggfuse.ripsat import viz

sys.modules[__name__] = viz
