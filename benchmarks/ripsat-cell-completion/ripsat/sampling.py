"""Compatibility import for eggfuse.ripsat.sampling."""

import sys

from eggfuse.ripsat import sampling

sys.modules[__name__] = sampling
