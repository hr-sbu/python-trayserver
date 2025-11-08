#!python3
# coding: utf-8
"""
Trayserver

This project collects a number of helpers and conveniently places them in the system tray.
Each module can be deactivated if not needed.

These modules are:

  Counter:  a simple counter in your system tray; use middle click to increase, tray menu to
            in-/decrease.

  Keep Awake:  keeps your computer from going to sleep, and/or into idle, and shows this in a
               tray icon accordingly.
               Double-Clicking the tray icon activates keeping awake in full mode.

  Denoiser:  changes the systems energy profile every 10 minutes to low consumption, thereby
             reducing or eliminating laptop fans so spin up.

  Desktop Watcher:  monitors which virtual desktop you are currently on, and displays this info
                    in a tray icon.
                    Uses the same tray icon as Keep Awake, just adds a desktop number to it.


You need to configure trayserver to use it.

Use the command line to create a sample config:

   $> trayserver.pyw --configfile trayserver.cfg --sampleconfig

"""
import sys
import os
import logging
import argparse
from typing import Optional
from PySide6 import QtWidgets as Qw, QtCore as Qc
import msgbox
import std_redirects
import config
import html_templates
import main_win

log = logging.getLogger(__name__)

MSG_FMT_DBG = "[{levelname:8} {asctime} {name}.{funcName}:{lineno:4}] {message}"
MSG_FMT_INF = "[{levelname:8} {asctime}]   {message}"
DATE_FMT = "%H:%M:%S"


def con_logging(level=None):
    if not level:
        level = logging.INFO
    if level < logging.INFO:
        fmt = MSG_FMT_DBG
    else:
        fmt = MSG_FMT_INF

    logging.raiseExceptions = False
    logging.captureWarnings(True)
    logging.basicConfig(stream=sys.stdout,
                        style='{',
                        format=fmt,
                        datefmt=DATE_FMT,
                        level=level,
                        force=True)


def find_config_file() -> Optional[str]:
    """
    Try to find a config file, by checking some paths for a file named as the script itself,
    with any of our known extensions.
    """
    try:
        script_path, script_full_fname = os.path.split(__file__)
        script_fname = os.path.splitext(script_full_fname)[0]
    except NameError:
        # python script is not a file, it seems...
        log.info('Python script path not found, using default')
        script_fname = 'trayserver'
        script_path = None

    paths = ['~', '.']
    if script_path:
        paths.append(script_path)
    extensions = ['.cfg', '.ini']

    for cfg_fname in [os.path.join(p, script_fname) for p in paths]:
        for e in extensions:
            fn = cfg_fname + e
            if os.path.exists(fn):
                return fn

    return None


class MsgboxArgParser(argparse.ArgumentParser):
    """
    Overwrites the print message method of the arg.parser, so output goes to a message box
    instead of the non-existing stdout.
    """

    def _print_message(self, message, _=None):
        msgbox.msg_box(title='Argument Parser',
                       message=message)


class MsgboxArgFormatter(argparse.HelpFormatter):
    """
    Simply changes the width parameter of the default help formatter, so
    the text would fit our msg_box.
    """

    def __init__(self,
                 prog,
                 indent_increment=2,
                 max_help_position=24,
                 width=50):
        super().__init__(prog, indent_increment, max_help_position, width)


def main():
    """
    Set up everything and launch the main window.
    """
    # redirect stdout/stderr properly
    redirector = std_redirects.StreamWatcher()
    redirector.replace_sys_streams()

    # parse args etc.
    argparser = MsgboxArgParser(description='Trayserver',
                                formatter_class=MsgboxArgFormatter)
    argparser.add_argument('-cfg', '--configfile',
        dest='cfg_fname',
        help='Where to find the config file (required)? Default: next to script, ~ or current dir.')

    argparser.add_argument('-v', '--verbose',
        dest='debug_logging',
        action='store_true',
        help='Enable debug logging')

    argparser.add_argument('--sampleconfig',
        dest='write_sample_cfg',
        action='store_true',
        help='Only write a sample config file to where -cfg points, and quit')

    argparser.add_argument('--samplehtmlconfig',
        dest='write_sample_html_cfg',
        action='store_true',
        help='Only write a sample HTML config file to where -cfg points, and quit')

    args = argparser.parse_args()
    if args.write_sample_cfg:
        if not args.cfg_fname:
            raise ValueError('must specify -cfg when writing a sample config!')
        with open(args.cfg_fname, mode='wt', encoding='utf8') as sample_cfg:
            sample_cfg.write(config.SAMPLE_CFG_FILE)
        return
    if args.write_sample_html_cfg:
        if not args.cfg_fname:
            raise ValueError('must specify -cfg when writing a sample config!')
        with open(args.cfg_fname, mode='wt', encoding='utf8') as sample_cfg:
            sample_cfg.write(html_templates.SAMPLE_HTML_CFG_FILE)
        return

    # configure logging
    con_logging(logging.DEBUG if args.debug_logging else logging.INFO)

    # load config
    if args.cfg_fname:
        cfg_fname = os.path.expanduser(args.cfg_fname)
    else:
        cfg_fname = find_config_file()
    if not cfg_fname:
        raise RuntimeError('no config file availabile')
    if not os.path.exists(cfg_fname):
        raise RuntimeError(f'config file not found: "{cfg_fname}"')
    cfg = config.Config(cfg_fname=cfg_fname)

    # init QT and run
    app = Qw.QApplication()
    app.styleHints().setColorScheme(Qc.Qt.ColorScheme.Light)

    main_window = main_win.TrayServerMain(redirector, cfg)
    main_window.show()

    rc = app.exec()
    sys.exit(rc)


if __name__ == '__main__':
    try:
        main()

    except Exception:
        msg, trace = msgbox.msg_exception(sys.exc_info())
        log.fatal(msg)
        log.debug(trace)
