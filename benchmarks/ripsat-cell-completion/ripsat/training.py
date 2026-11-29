"""Compatibility import for eggfuse.ripsat.training."""

import sys

from eggfuse.ripsat import training

sys.modules[__name__] = training
