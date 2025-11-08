#!python3
# coding: utf-8
"""
Since we use quite a few icons in this project, painting them is done in this module.
"""
from typing import Optional
from PySide6 import QtGui as Qg, QtCore as Qc

ROMAN_NUMS = [(1000, 'M'), (900, 'CM'), (500, 'D'), (100, 'C'), (90, 'XC'), (50, 'L'), (40, 'XL'),
              (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')]


def to_roman(i: int, result='') -> str:
    """
    Convert any number to roman literals.
    """
    for value, numeral in ROMAN_NUMS:
        while i >= value:
            result += numeral
            i -= value
    return result


def make_desktop_icon(desktop_no:Optional[int],
                      keep_awake:bool,
                      tickler:bool,
                      size:int=16) -> Qg.QIcon:
    """
    The icon for our desktop watcher (a screen sort-of) with optional background (for keep awake)
    color when keeping awake.
    """
    pixmap = Qg.QPixmap(size, size)
    pixmap.fill(Qg.QColor(0, 0, 0, 0))  # init with transparent background
    painter = Qg.QPainter(pixmap)

    if desktop_no is not None and desktop_no % 2 == 1:
        col_text = Qg.QColor(255, 255, 255)
        col_back = Qg.QColor(50, 50, 50)
    else:
        col_text = Qg.QColor(0, 0, 0)
        col_back = Qg.QColor(210, 210, 210)

    if tickler:
        col_back = Qg.QColor(233, 166, 22)
    elif keep_awake:
        col_back = Qg.QColor(150, 167, 17)

    painter.setPen(Qg.QPen(Qg.QColor(0, 0, 0)))
    painter.drawRect(1, 1, size - 2, size - 4)
    painter.drawLine(1, size - 1, size - 1, size - 1)

    painter.setPen(Qg.QPen(Qg.QColor(210, 210, 210)))
    painter.fillRect(0, 0, size - 1, size - 3, Qg.QBrush(col_back))
    painter.drawRect(0, 0, size - 2, size - 4)
    painter.drawLine(0, size - 2, size - 2, size - 2)

    if desktop_no is not None:
        deskno = to_roman(desktop_no + 1)
        f = Qg.QFont('Cambria', int(size / 2.5), Qg.QFont.Weight.Bold)
        f.setStretch(120)
        painter.setFont(f)
        painter.setPen(Qg.QPen(col_text))
        painter.drawText(0, 0, size - 1, size - 4,
                         Qc.Qt.AlignmentFlag.AlignCenter | Qc.Qt.AlignmentFlag.AlignHCenter,
                         str(deskno))

    painter.end()
    return Qg.QIcon(pixmap)


def make_boxed_icon(text:Optional[str]=None,
                    bg:Optional[tuple[int, int, int]]=None,
                    size=16) -> Qg.QIcon:
    """
    A boxed icon used for our counter (showing numbers) or alerts (with background color).
    """
    pixmap = Qg.QPixmap(size, size)
    if not bg:
        pixmap.fill(Qg.QColor(0, 0, 0, 0))  # init with transparent background
    else:
        pixmap.fill(Qg.QColor(bg[0], bg[1], bg[2], 255))
    painter = Qg.QPainter(pixmap)

    if text:
        painter.setFont(Qg.QFont('Calibri', size // 2))
        painter.setPen(Qg.QPen(Qg.QColor(0, 0, 0)))
        painter.drawText(1, 1, size - 1, size - 1,
                         Qc.Qt.AlignmentFlag.AlignCenter | Qc.Qt.AlignmentFlag.AlignHCenter,
                         str(text))
        painter.setPen(Qg.QPen(Qg.QColor(255, 255, 255)))
        painter.drawText(0, 0, size - 1, size - 1,
                         Qc.Qt.AlignmentFlag.AlignCenter | Qc.Qt.AlignmentFlag.AlignHCenter,
                         str(text))

    painter.setPen(Qg.QPen(Qg.QColor(0, 0, 0)))
    painter.drawRect(1, 1, size - 2, size - 2)
    painter.setPen(Qg.QPen(Qg.QColor(255, 255, 255)))
    painter.drawRect(0, 0, size - 2, size - 2)

    painter.end()
    return Qg.QIcon(pixmap)


def make_counter_icon(text:Optional[str]=None,
                      size=16) -> Qg.QIcon:
    return make_boxed_icon(text=text, bg=None, size=size)


def make_alarm_icon(alarm_on:bool):
    return make_boxed_icon('!' if alarm_on else 'ok', (240, 10, 10) if alarm_on else (10, 180, 10))


def dummy_icon(size=16):
    """
    Just a transparent dummy icon.
    """
    pixmap = Qg.QPixmap(size, size)
    pixmap.fill(Qg.QColor(0, 0, 0, 0))
    return Qg.QIcon(pixmap)
