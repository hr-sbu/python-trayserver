#!python3
# coding: utf-8
"""
Runs applications via URL calls.

The web server catches /runner-Calls, which are transmitted here.
Each call only contains the runner target, which is a combination of
 - name (=target)
 - command line
 - parameters

This module makes the actual call to the system.
"""
import logging
from ctypes import windll
from typing import Optional, Mapping, Any
from PySide6 import QtCore as Qc
from config import RunTarget
import str_fmt_helper

log = logging.getLogger(__name__)

SW_SHOWDEFAULT = 10
KNOWN_ERRORS = {0: ('ERROR_SUCCESS',
                    'The operation completed successfully'),
                2: ('ERROR_FILE_NOT_FOUND / SE_ERR_FNF',
                    'The system cannot find the file specified'),
                3: ('ERROR_PATH_NOT_FOUND / SE_ERR_PNF',
                    'The system cannot find the path specified'),
                5: ('SE_ERR_ACCESSDENIED',
                    'The operating system denied access to the specified file'),
                8: ('SE_ERR_OOM',
                    'There was not enough memory to complete the operation'),
                11: ('ERROR_BAD_FORMAT',
                     'An attempt was made to load a program with an incorrect format'),
                26: ('SE_ERR_SHARE',
                     'A sharing violation occurred'),
                27: ('SE_ERR_ASSOCINCOMPLETE',
                     'The file name association is incomplete or invalid'),
                28: ('SE_ERR_DDETIMEOUT',
                     'The DDE transaction could not be completed because the request timed out'),
                29: ('SE_ERR_DDEFAIL',
                     'The DDE transaction failed'),
                30: ('SE_ERR_DDEBUSY',
                     'The DDE transaction could not be completed because other DDE transactions were being processed'),
                31: ('SE_ERR_NOASSOC',
                     'There is no application associated with the given file name extension. This error will also be returned if you attempt to print a file that is not printable'),
                32: ('SE_ERR_DLLNOTFOUND',
                     'The specified DLL was not found'),
                }


def run_file(cmd, params=None):
    """Tell the OS to start a file."""
    # similar to os.startfile, but with support for parameters
    retval = windll.shell32.ShellExecuteW(None, "open", cmd, params, None, SW_SHOWDEFAULT)
    if retval > 32:
        return  # see MSDN description for ShellExecute function for why 32...

    if retval in KNOWN_ERRORS:
        error_msg = KNOWN_ERRORS[retval]
        raise RuntimeError(f"Call error: {error_msg[0]} ({retval}): {error_msg[1]}")

    raise RuntimeError(f"Call error: {retval}")


class Runner(Qc.QObject):

    def __init__(self, targets:Optional[list[RunTarget]]):
        self._targets:dict[str, RunTarget] = dict()
        if targets:
            self.set_targets(targets)

    def set_targets(self, targets:list[RunTarget]):
        self._targets = {target.name:target for target in targets}

    def get_target_details(self, target_name:str) -> Optional[RunTarget]:
        return self._targets.get(target_name, None)

    @Qc.Slot(str, dict)  # type: ignore
    def run_target(self, target_name:str,
                   parameters:Optional[Mapping[str, Any]]=None):
        if target_name in self._targets:
            target = self._targets[target_name]
            param_str = str_fmt_helper.insert_values(formatted_str=target.params,
                                                     values=parameters)
            log.debug('runner call to: %s, params: %s -> "%s"', target_name, parameters, param_str)
            run_file(target.cmd, param_str)
        else:
            log.warning('runner not found: %s', target_name)
