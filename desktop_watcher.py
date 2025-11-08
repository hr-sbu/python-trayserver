#!python3
# coding: utf-8
"""
Trayserver's Desktop Watcher module keeps track of the current desktop you are on.

In Windows, you can create virtual desktops and move between them, but there's no indication
on which one you currently are, which is even more confusing when animations are turned off in
Windows.

The Desktop Watcher class queries every few seconds which desktop we are currently on, and reports
any changes via Signal to the UI, which then updates a tray icon accordingly.

With Win11 a lot of work seems to be underway, see link below.
Usually the interface changes (not the part we're interested in, though), and the IIDs for
IVirtualDesktop and IVirtualDesktopManagerInternal

https://github.com/dankrusi/WindowsVirtualDesktopHelper/tree/main/Source/VirtualDesktopAPI/Implementation

"""
import ctypes
import logging
import time
from typing import Any
from ctypes import wintypes
import comtypes
from PySide6 import QtCore as Qc

logging.getLogger('comtypes').setLevel(logging.WARN)  # do not use the app's log level! (comtypes is very chatty)
log = logging.getLogger(__name__)

CLSID_ImmersiveShell = '{C2F03A33-21F5-47FA-B4BB-156362A2F239}'
CLSID_VirtualDesktopManagerInternal = '{C5E0CDCA-7B6E-41B2-9FC4-D93975CC467B}'
IID_IServiceProvider = '{6D5140C1-7436-11CE-8034-00AA006009FA}'
IID_IVirtualDesktop = '{3F07F4BE-B107-441A-AF0F-39D82529072C}'
IID_IVirtualDesktopManagerInternal = '{53F5CA0B-158F-4124-900C-057158060B27}'


class IServiceProvider(comtypes.IUnknown):
    _case_insensitive_ = True
    _iid_ = comtypes.GUID(IID_IServiceProvider)
    _idlflags_:Any = []
    _methods_ = [
        comtypes.COMMETHOD(['local', 'in'], ctypes.HRESULT, 'QueryService',
                           (['in'], ctypes.POINTER(comtypes.GUID), 'guidService'),
                           (['in'], ctypes.POINTER(comtypes.GUID), 'riid'),
                           (['out'], ctypes.POINTER(ctypes.wintypes.LPVOID), 'ppvObject'))
        ]


class IObjectArray(comtypes.IUnknown):
    _case_insensitive_ = True
    _iid_ = None
    _idlflags_:Any = []
    _methods_ = [
        comtypes.COMMETHOD([], ctypes.HRESULT, 'GetCount',
                           (['out'], ctypes.POINTER(wintypes.UINT), 'pcObjects')),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'GetAt',
                           (['in'], wintypes.UINT, 'uiIndex'),
                           (['in'], ctypes.POINTER(comtypes.GUID), 'riid'),
                           (['out', 'iid_is'], ctypes.POINTER(ctypes.wintypes.LPVOID), 'ppv'))
        ]


class IVirtualDesktop(comtypes.IUnknown):
    _case_insensitive_ = True
    _iid_ = comtypes.GUID(IID_IVirtualDesktop)
    _idlflags_:Any = []
    _methods_ = [
        # unused functions still need to be declared, otherwise NPEs occur
        comtypes.COMMETHOD([], ctypes.HRESULT, 'IsVisible__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'GetID',
                           (['out'], ctypes.POINTER(comtypes.GUID), 'pGuid')),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'GetName__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'GetWallpaperPath__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'IsRemote__UNUSED')
        ]


class IVirtualDesktopManagerInternal(comtypes.IUnknown):
    _case_insensitive_ = True
    _iid_ = comtypes.GUID(IID_IVirtualDesktopManagerInternal)
    _idlflags_:Any = []
    _methods_ = [
        # unused functions still need to be declared, otherwise NPEs occur
        # (they can be complete bogus/empty, though)
        comtypes.COMMETHOD([], ctypes.HRESULT, 'GetCount__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'MoveViewToDesktop__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'CanViewMoveDesktops__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, "GetCurrentDesktop",
                           (['out'], ctypes.POINTER(ctypes.POINTER(IVirtualDesktop)), 'desktop')),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'GetDesktops',
                           (['out'], ctypes.POINTER(ctypes.POINTER(IObjectArray)), 'ppDesktops')),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'GetAdjacentDesktop__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'SwitchDesktop__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'CreateDesktop__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'MoveDesktop__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'RemoveDesktop__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'FindDesktop__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'GetDesktopSwitchIncludeExcludeViews__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'SetDesktopName__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'SetDesktopWallpaper__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'UpdateWallpaperPathForAllDesktops__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'CopyDesktopState__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'CreateRemoteDesktop__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'SwitchRemoteDesktop__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'SwitchDesktopWithAnimation__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'GetLastActiveDesktop__UNUSED'),
        comtypes.COMMETHOD([], ctypes.HRESULT, 'WaitForAnimationToComplete__UNUSED'),
        ]


class DesktopWatcher(Qc.QObject):
    """
    Stripped down version of the following work:
    - https://raw.githubusercontent.com/DanEdens/Virtual_Desktops_Plugin/master/Virtualdesktops/__int__.py
    - https://raw.githubusercontent.com/ipaleka/arrangeit/master/arrangeit/windows/vdi.py

    Win11 still seems to change A LOT around this COM interface, currently implementing 23H2_2921...
    https://github.com/dankrusi/WindowsVirtualDesktopHelper/tree/main/Source/VirtualDesktopAPI/Implementation
    """
    desktop_changed = Qc.Signal(int)
    interval_seconds:int = 1

    def __init__(self, parent=None):
        super().__init__(parent)

        self._internal_manager = self._all_desktops = None

        self._last_known_desktop = None

        self._poll_timer = Qc.QTimer()
        self._poll_timer.setTimerType(Qc.Qt.TimerType.VeryCoarseTimer)
        self._poll_timer.setInterval(self.interval_seconds * 1000)
        self._poll_timer.timeout.connect(self._check_for_change)

        self._poll_timer.start()

    @Qc.Slot()
    def _check_for_change(self):
        new_desktop = self.current_desktop
        if new_desktop != self._last_known_desktop:
            log.debug('detected desktop change: %s -> %s', self._last_known_desktop, new_desktop)
            self._last_known_desktop = new_desktop
            self.desktop_changed.emit(new_desktop)

    @property
    def internal_manager(self):
        if not self._internal_manager:
            service_provider = comtypes.CoCreateInstance(comtypes.GUID(CLSID_ImmersiveShell),
                                                         IServiceProvider,
                                                         comtypes.CLSCTX_LOCAL_SERVER)
            self._internal_manager = comtypes.cast(
                service_provider.QueryService(comtypes.GUID(CLSID_VirtualDesktopManagerInternal),
                                              comtypes.GUID(IID_IVirtualDesktopManagerInternal)
                                              ),
                ctypes.POINTER(IVirtualDesktopManagerInternal))
        return self._internal_manager

    @property
    def all_desktops(self):
        if not self._all_desktops:
            self._all_desktops = []
            desks = self.internal_manager.GetDesktops()
            for no in range(desks.GetCount()):
                desk = desks.GetAt(no,
                                   comtypes.GUID(IID_IVirtualDesktop)
                                   )
                desk = comtypes.cast(desk, ctypes.POINTER(IVirtualDesktop))
                self._all_desktops.append((no, desk.GetID()))

        return self._all_desktops

    @property
    def current_desktop(self):
        desk_guid = self.internal_manager.GetCurrentDesktop().GetID()
        for no, guid in self.all_desktops:
            if desk_guid == guid:
                return no

        self._all_desktops = None  # internals may have gotten out of sync, clear cache...
        return None


def testing():
    """
    A simple testing loop, so we can run from Eclipse/Console.
    Required since things changed a lot in Win11...
    """
    print('testing loop, press Ctrl+C to abort')
    service_provider = comtypes.CoCreateInstance(comtypes.GUID(CLSID_ImmersiveShell),
                                                 IServiceProvider,
                                                 comtypes.CLSCTX_LOCAL_SERVER)

    internal_manager = comtypes.cast(
        service_provider.QueryService(comtypes.GUID(CLSID_VirtualDesktopManagerInternal),
                                      comtypes.GUID(IID_IVirtualDesktopManagerInternal)
                                      ),
        ctypes.POINTER(IVirtualDesktopManagerInternal))

    all_desks = []
    desks = internal_manager.GetDesktops()
    for no in range(desks.GetCount()):
        desk = desks.GetAt(no,
                           comtypes.GUID(IID_IVirtualDesktop)
                           )
        desk = comtypes.cast(desk, ctypes.POINTER(IVirtualDesktop))
        all_desks.append((no, desk.GetID()))

    last_no = None
    while True:
        desk_guid = internal_manager.GetCurrentDesktop().GetID()
        found = False
        for no, guid in all_desks:
            if desk_guid == guid:
                found = True
                if no != last_no:
                    print('changed to known desktop: ', no)
                    last_no = no
        if not found:
            print('unknown desktop', desk_guid)

        time.sleep(1)


if __name__ == '__main__':
    testing()
