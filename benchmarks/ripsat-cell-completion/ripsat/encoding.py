"""Compatibility import for eggfuse.ripsat.encoding."""

import sys

from eggfuse.ripsat import encoding

sys.modules[__name__] = encoding
