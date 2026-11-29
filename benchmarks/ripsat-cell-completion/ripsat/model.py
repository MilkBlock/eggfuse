"""Compatibility import for eggfuse.ripsat.model."""

import sys

from eggfuse.ripsat import model

sys.modules[__name__] = model
