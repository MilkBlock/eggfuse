"""Compatibility import for eggfuse.ripsat.evaluation."""

import sys

from eggfuse.ripsat import evaluation

sys.modules[__name__] = evaluation
