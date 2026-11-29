"""Compatibility import for eggfuse.ripsat.batching."""

import sys

from eggfuse.ripsat import batching

sys.modules[__name__] = batching
