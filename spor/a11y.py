"""Reads the screen through AT-SPI."""
import sys

from . import a11y_linux as _impl

sys.modules[__name__] = _impl   # `from . import a11y` gives that module
