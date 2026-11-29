"""Compatibility import for eggfuse.ripsat.data."""

import sys

from eggfuse.ripsat import data

sys.modules[__name__] = data
