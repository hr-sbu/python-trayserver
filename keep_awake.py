#!python3
# coding: utf-8
"""
Trayserver Module for keeping your PC from sleeping.

Use the KeepAwake object to enable or disable keeping the system awake, either by
 - setting the execution state to 'system & screen needed'
 - sending a virtual key stroke to the system, thereby preventing idle detection to fire (=tickling)
 - or both

The only parameter is the tickle interval, which is usually between 30 and 90 seconds to work
properly.
"""
import ctypes
import logging
from ctypes import windll, wintypes
from PySide6 import QtCore as Qc
from typing import Optional

# keepawake system states
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

# Tickler stuff
KEYEVENTF_KEYUP = 0x2
INPUT_KEYBOARD = 0x1
ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk' , wintypes.WORD),
                ('wScan', wintypes.WORD),
                ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD),
                ('dwExtraInfo', ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx' , wintypes.LONG),
                ('dy', wintypes.LONG),
                ('mouseData', wintypes.DWORD),
                ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD),
                ('dwExtraInfo', ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [('uMsg' , wintypes.DWORD),
                ('wParamL', wintypes.WORD),
                ('wParamH', wintypes.WORD)]


class DUMMYUNIONNAME(ctypes.Union):
    _fields_ = [('mi', MOUSEINPUT),
                ('ki', KEYBDINPUT),
                ('hi', HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ['u']
    _fields_ = [('type', wintypes.DWORD),
                ('u', DUMMYUNIONNAME)]


def __zerocheck(result, _, __):
    # result, func, args
    if result == 0:
        raise ctypes.WinError(ctypes.get_last_error())
    return result


user32 = ctypes.WinDLL('user32', use_last_error=True)
SendInput = user32.SendInput
SendInput.argtypes = wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int
SendInput.restype = wintypes.UINT
SendInput.errcheck = __zerocheck


def send_vkcode(vk):
    """
    Using WinAPI stuff above to send the key stroke to system.
    """
    # pylint: disable=attribute-defined-outside-init, no-member
    logging.debug('vkey press: %s', vk)
    i = INPUT()
    i.type = INPUT_KEYBOARD
    i.ki = KEYBDINPUT(vk, 0, 0, 0, 0)
    SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))
    i.ki.dwFlags |= KEYEVENTF_KEYUP
    SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))


def set_keep_awake(turn_on:bool):
    """
    Set the thread's (probably the main app's thread, but doesn't really matter if it works)
    execution state, signalling that display and system are required, thereby preventing both
    standby and monitor off.
    """
    logging.debug('keep awake: %s', turn_on)
    if turn_on:
        windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS
                                                | ES_SYSTEM_REQUIRED
                                                | ES_DISPLAY_REQUIRED)
    else:
        windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)


class KeepAwake(Qc.QObject):
    keep_awake_changed = Qc.Signal(bool)
    tickling_changed = Qc.Signal(bool)

    def __init__(self, tickler_interval:Optional[int], parent=None):
        """
        tickler_interval is in seconds, a good value would be 30-60 seconds
        """
        super().__init__(parent)

        self.keeping_awake:bool = False
        self.tickling:bool = False

        def tickle_keypress():
            send_vkcode(0x0F)  # a "not set" virtual key

        self._tickle_timer:Optional[Qc.QTimer] = None
        if tickler_interval:
            self._tickle_timer = Qc.QTimer()
            self._tickle_timer.setTimerType(Qc.Qt.TimerType.VeryCoarseTimer)
            self._tickle_timer.setInterval(tickler_interval * 1000)
            self._tickle_timer.timeout.connect(tickle_keypress)

    def is_tickling_available(self):
        return self._tickle_timer is not None

    @Qc.Slot()
    def keep_awake(self):
        if self.keeping_awake:
            return
        logging.debug('keep awake turned on')
        set_keep_awake(turn_on=True)
        self.keeping_awake = True
        self.keep_awake_changed.emit(True)

    @Qc.Slot()
    def enable_tickling(self):
        if not self._tickle_timer:
            raise RuntimeError('tickle timer is not configured')
        if self.tickling:
            return
        logging.debug('keep awake tickler turned on')
        self._tickle_timer.start()
        self.tickling = True
        self.tickling_changed.emit(True)

    @Qc.Slot()
    def keep_awake_tickling(self):
        self.keep_awake()
        if self._tickle_timer:
            self.enable_tickling()

    @Qc.Slot()
    def disable_all(self):
        if self.tickling:
            logging.debug('keep awake tickler turned off')
            self._tickle_timer.stop()
            self.tickling = False
            self.tickling_changed.emit(False)
        if self.keeping_awake:
            logging.debug('keep awake turned off')
            set_keep_awake(turn_on=False)
            self.keeping_awake = False
            self.keep_awake_changed.emit(False)
