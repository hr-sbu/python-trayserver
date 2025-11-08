#!python3
# coding: utf-8
"""
Trayserver Denoiser module.

As it turned out, changing the Windows Energy profile in my taskbar resulted in my Laptop
stopping its annoying cooler fans instantly.

As it also turned out, this setting can be toggled manually, so here we are.

This module implements a simple Denoiser class, which houses the timer for doing exactly
that every 10 minutes, or whatever interval you specify.

Note, changing the power settings causes some message to appear in Windows' event logs.
"""
import uuid
import ctypes  # @UnusedImport
import logging
from ctypes import windll, wintypes  # @UnusedImport
from PySide6 import QtCore as Qc

log = logging.getLogger(__name__)


class GUID(ctypes.Structure):
    _fields_ = [
        ('Data1', wintypes.DWORD),
        ('Data2', wintypes.WORD),
        ('Data3', wintypes.WORD),
        ('Data4', wintypes.BYTE * 8)
    ]

    def __init__(self, uuid_):
        ctypes.Structure.__init__(self)
        self.Data1, self.Data2, self.Data3, self.Data4[0], self.Data4[1], rest = uuid_.fields
        for i in range(2, 8):
            self.Data4[i] = rest >> (8 - i - 1) * 8 & 0xff


# GUIDs can be found here by setting the slider manually:
# HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\
# ...  Control\Power\User\PowerSchemes\
# ...  ActiveOverlayAcPowerScheme   or   ActiveOverlayDcPowerScheme
POWER_LVL_LOW = GUID(uuid.UUID('961cc777-2547-4f9d-8174-7d86181b8a7a'))
POWER_LVL_MEDIUM = GUID(uuid.UUID('00000000-0000-0000-0000-000000000000'))
# POWER_LVL_HIGH = GUID(uuid.UUID('ded574b5-45a0-4f42-8737-46345c09c238'))


class Denoiser(Qc.QObject):

    def __init__(self, interval_minutes:int, parent=None):
        super().__init__(parent)

        self._timer = Qc.QTimer()
        self._timer.setTimerType(Qc.Qt.TimerType.VeryCoarseTimer)
        self._timer.setInterval(interval_minutes * 60 * 1000)
        self._timer.timeout.connect(self.denoise)

    def denoise(self):
        """
        Quickly changes the power level from current to medium to low, thereby making the system
        reduce its fan rotation.
        """
        log.debug('switching active power scheme')
        ctypes.windll.powrprof.PowerSetActiveOverlayScheme(POWER_LVL_MEDIUM)
        ctypes.windll.powrprof.PowerSetActiveOverlayScheme(POWER_LVL_LOW)

    @Qc.Slot()
    def start(self):
        log.debug('start denoise timer')
        self._timer.start()

    @Qc.Slot()
    def stop(self):
        log.debug('stop denoise timer')
        self._timer.stop()
