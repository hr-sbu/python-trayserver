#!python3
# coding: utf-8
"""
Implements the non-visuals of our Counter module.

The Counter objects keeps track of a single counter, which can be seen and changed from a tray icon
very simple.

Communication to UI is done via signals.
"""
import os
import pickle
import logging
from datetime import date
from typing import Optional
from PySide6 import QtCore as Qc

log = logging.getLogger(__name__)


class Counter(Qc.QObject):
    count_changed = Qc.Signal(int)

    def __init__(self, counter_store_fname:str, parent=None):
        super().__init__(parent)
        self.current_count:Optional[int] = None
        self.store_fname:str = counter_store_fname

    def load_counter(self):
        if not self.store_fname:
            raise RuntimeError('missing counter store filename')

        if not os.path.exists(self.store_fname):
            log.debug('counter storage file not found: %s', self.store_fname)
            return

        with open(self.store_fname, mode='rb') as counter_file:
            when, count = pickle.load(counter_file)
            if when != date.today():
                log.debug('counter storage found, but is not from today: %s', when)
                return
            log.debug('counter loaded from storage: %s', count)
            self.current_count = count

    def save_counter(self):
        log.debug('store counter (%s) to file: %s', self.current_count, self.store_fname)
        with open(self.store_fname, mode='wb') as counter_file:
            data = (date.today(), self.current_count)
            pickle.dump(data, counter_file)

    def change_by(self, delta:int):
        if not delta:
            return
        if self.current_count is None:
            self.current_count = 0
        self.current_count += delta
        if self.store_fname:
            self.save_counter()
        self.count_changed.emit(self.current_count)

    @Qc.Slot()
    def increase(self):
        self.change_by(1)

    @Qc.Slot()
    def decrease(self):
        self.change_by(-1)
