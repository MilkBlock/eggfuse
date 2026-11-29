"""Compatibility import for eggfuse.ripsat.rollout."""

import sys

from eggfuse.ripsat import rollout

sys.modules[__name__] = rollout
