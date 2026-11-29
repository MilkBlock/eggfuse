"""Compatibility import for eggfuse.ripsat.native."""

import sys

from eggfuse.ripsat import native

sys.modules[__name__] = native
