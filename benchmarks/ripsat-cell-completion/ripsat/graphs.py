"""Compatibility import for eggfuse.ripsat.graphs."""

import sys

from eggfuse.ripsat import graphs

sys.modules[__name__] = graphs
