#!python3
# coding: utf-8
"""
Show a default system type message box, only using WinAPI.

See also:
https://learn.microsoft.com/de-de/windows/win32/api/winuser/nf-winuser-messageboxw
"""
import ctypes
import traceback
import textwrap
from enum import Enum


class Icon(Enum):
    NO_ICON = 0x0
    STOP = 0x10
    QUESTION = 0x20
    EXCLAMATION = 0x30
    INFORMATION = 0x40


class Buttons(Enum):
    OK = 0x0
    OK_CANCEL = 0x1
    ABORT_RETRY_IGNORE = 0x2
    YES_NO_CANCEL = 0x3
    YES_NO = 0x4
    RETRY_CANCEL = 0x5
    CANCEL_TRY_CONTINUE = 0x6
    HELP = 0x4000


class DefaultButton(Enum):
    FIRST = 0x0
    SECOND = 0x100
    THIRD = 0x200
    FOURTH = 0x300


class PushedButton(Enum):
    UNKNOWN = 0  # I've added this one to indicate an unknown return value
    ABORT = 3
    CANCEL = 2
    CONTINUE = 11
    IGNORE = 5
    NO = 7
    OK = 1
    RETRY = 4
    TRY_AGAIN = 10
    YES = 6


def msg_box(title:str, message:str,
            icon:Icon=Icon.NO_ICON,
            buttons:Buttons=Buttons.OK,
            default_button:DefaultButton=DefaultButton.FIRST) -> PushedButton:
    """
    Display a message box using a system/WinAPI call.
    """
    flags = icon.value & buttons.value & default_button.value
    rv = ctypes.windll.user32.MessageBoxW(0,  # no parent window
                                          message,
                                          title,
                                          flags)
    try:
        return PushedButton(rv)
    except ValueError:
        return PushedButton.UNKNOWN


def msg_exception(exception_info) -> tuple[str, str]:
    """
    Shows the current exception as a message box, and returns both
    message and trace for further inspection/processing.
    """
    ex_type, ex_value, ex_tb = exception_info  # from sys.exc_info()

    ex_msg = trace = ''

    if ex_type and ex_value and ex_tb:
        ex_msg += f'{ex_type.__name__}:  {ex_value}'
        for n, t in enumerate(traceback.format_exception(ex_type, ex_value, ex_tb), start=1):
            t = t.rstrip()  # remove trailing whitespace to make the following work
            while t.endswith('^'):
                # remove trailing carets (which usually underline the error)
                # unfortunately this does not look useful when wrapping the text...
                t = t[:-1]
            trace += '\n'.join(textwrap.wrap(f'{n:02}   {t.strip()}',
                                             width=50,
                                             subsequent_indent='       ')
                               ) + '\n'
    else:
        ex_msg += 'Unknown Error'
        trace = '(no trace available)'

    msg = f'{ex_msg}\n\nTrace:\n{trace}'
    _ = msg_box(title='Error', message=msg, icon=Icon.STOP)

    return msg, trace
