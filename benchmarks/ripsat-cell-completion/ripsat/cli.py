"""Compatibility import for eggfuse.ripsat.cli."""

import sys

from eggfuse.ripsat import cli

sys.modules[__name__] = cli
