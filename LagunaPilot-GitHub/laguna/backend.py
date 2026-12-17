# SPDX-License-Identifier: GPL-3.0-only
"""Selects the OS backend: Win32 on Windows, X11 (XTest) elsewhere."""
import sys
from .errors import StopRun
if sys.platform=='win32':
    from .windows import CaptureProvider,MouseAdapter,dpi,f8_down
else:
    from .x11 import CaptureProvider,MouseAdapter,dpi,f8_down
__all__=['CaptureProvider','MouseAdapter','StopRun','dpi','f8_down']
