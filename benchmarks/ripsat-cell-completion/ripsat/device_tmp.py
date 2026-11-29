"""Compatibility import for eggfuse.ripsat.device_tmp."""

import sys

from eggfuse.ripsat import device_tmp

sys.modules[__name__] = device_tmp
