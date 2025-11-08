#!python3
# coding: utf-8
"""
The main window of Tray Server.
"""
import logging
from typing import Optional
from PySide6 import QtWidgets as Qw, QtCore as Qc, QtGui as Qg
import icons
from config import Config
from counter import Counter
from desktop_watcher import DesktopWatcher
from std_redirects import StreamWatcher
from keep_awake import KeepAwake
from denoiser import Denoiser
from server import ServerThread
from runner import Runner
from todo_list import TodoList

log = logging.getLogger(__name__)


class TrayServerMain(Qw.QMainWindow):
    TRAY_ICON_SIZE = 16
    LOG_FONT = Qg.QFont('Consolas', 9)

    def __init__(self, stream_redirector:StreamWatcher, configuration:Config, parent=None):
        super().__init__(parent)

        # instance variables
        self.counter:Optional[Counter] = None
        self.desktop_watcher:Optional[DesktopWatcher] = None
        self.keep_awake:Optional[KeepAwake] = None
        self.denoiser:Optional[Denoiser] = None
        self.runner:Optional[Runner] = None
        self.todo:Optional[TodoList] = None
        self._server_thread:Optional[ServerThread] = None

        self.cfg = configuration
        self.stream_redirector = stream_redirector
        self._keepawake_menuitem_for_external_toggling:Optional[Qg.QAction] = None

        # load all modules
        self.load_modules()

        # set up icons
        tray_menu = self._make_tray_menu()
        self._tray_icon_counter = None
        if (self.cfg.active_modules.counter
            or not (self.cfg.active_modules.desktop_watcher
                    or self.cfg.active_modules.keep_awake)
            ):
            # originally this icon is used for our counter only , but if the other icon is not
            # shown, use it as a dummy sort of, otherwise the window would be inaccessible
            self._tray_icon_counter = self._make_tray_icon_counter(tray_menu)

        self._tray_icon_desktop = None
        if self.cfg.active_modules.desktop_watcher or self.cfg.active_modules.keep_awake:
            self._tray_icon_desktop = self._make_tray_icon_deskwatch(tray_menu)

        # add log view for main window
        log_tabs = Qw.QTabWidget()
        self.box_stdout = Qw.QPlainTextEdit()
        self.box_stdout.setFont(self.LOG_FONT)
        self.box_stdout.setMinimumWidth(600)
        self.box_stdout.setMinimumHeight(400)

        self.box_stderr = Qw.QPlainTextEdit()
        self.box_stderr.setFont(self.LOG_FONT)
        self.box_stderr.setMinimumWidth(600)
        self.box_stderr.setMinimumHeight(400)

        log_tabs.addTab(self.box_stdout, 'StdOut')
        log_tabs.addTab(self.box_stderr, 'StdErr')

        btn_refresh = Qw.QPushButton('Refresh Logs')
        btn_refresh.clicked.connect(self.refresh_logs)

        btn_minimize = Qw.QPushButton('Minimize to Tray')
        btn_minimize.clicked.connect(self.hide_window)

        btn_quit = Qw.QPushButton('Shutdown && Quit')
        btn_quit.clicked.connect(self.close)

        # compile the main window layout
        layout = Qw.QVBoxLayout()
        layout.addWidget(log_tabs)

        buttons = Qw.QHBoxLayout()
        buttons.addWidget(btn_refresh)
        buttons.addWidget(btn_minimize)
        buttons.addWidget(btn_quit)
        layout.addLayout(buttons)

        central_widget = Qw.QWidget()
        central_widget.setLayout(layout)
        self.setCentralWidget(central_widget)

        # set up main window
        self.setWindowTitle('Tray Server')
        self.setWindowIcon(icons.make_boxed_icon(text='ts', size=32))
        log.debug('Main Win initialized, minimizing')
        self.hide_window()

        # engage!
        if self._server_thread:
            self._server_thread.start_server()
        if self._tray_icon_counter:
            self._tray_icon_counter.show()
        if self._tray_icon_desktop:
            self._tray_icon_desktop.show()
        self._tray_hack()

    def reload_modules(self):
        log.info('reloading config and all modules')
        # first stop the web server
        if self._server_thread:
            self._server_thread.stop_server()
            self._server_thread.quit()

        # now unload all modules
        self.counter = None
        self.desktop_watcher = None
        self.keep_awake = None
        self.denoiser = None
        self.runner = None
        self.todo = None
        self._server_thread = None

        # reload the config and all modules
        self.cfg.reload()
        self.load_modules()
        if self._server_thread:
            self._server_thread.start_server()

    def load_modules(self):
        # all our modules
        if any((self.cfg.active_modules.runner,
                self.cfg.active_modules.todo,
                self.cfg.active_modules.keep_awake,
                self.cfg.active_modules.counter,
                self.cfg.active_modules.html_templates,
                self.cfg.active_modules.websrv_routes)):
            # add server if any other module can make use of it
            self._server_thread = ServerThread(
                add_runner=self.cfg.active_modules.runner,
                add_todo=self.cfg.active_modules.todo,
                add_keepawake=self.cfg.active_modules.keep_awake,
                add_counter=self.cfg.active_modules.counter,
                html_templates=self.cfg.html_template_configs,
                websrv_routes=self.cfg.websrv_routes,
                host=self.cfg.webserver_config.host,
                port=self.cfg.webserver_config.port)
            self._server_thread.start()

        if self.cfg.active_modules.counter:
            log.debug('activating Counter')
            self.counter = Counter(self.cfg.counter_config.count_storage_fname)
            self.counter.count_changed.connect(self._on_counter_update)
            self.counter.load_counter()
            self._server_thread.called_count_change.connect(self._on_web_counter_change)

        if self.cfg.active_modules.desktop_watcher:
            log.debug('activating Desktop Watcher')
            self.desktop_watcher = DesktopWatcher()
            self.desktop_watcher.desktop_changed.connect(self._on_desktop_changed)

        if self.cfg.active_modules.keep_awake:
            log.debug('activating Keep Awake')
            self.keep_awake = KeepAwake(self.cfg.keepawake_config.tickle_interval)
            self.keep_awake.keep_awake_changed.connect(self._on_keepawake_changed)
            self.keep_awake.tickling_changed.connect(self._on_keepawake_changed)
            self._server_thread.called_keepawake.connect(self._on_web_keepawake)

        if self.cfg.active_modules.denoiser:
            self.denoiser = Denoiser(self.cfg.denoiser_config.denoise_interval)

        if self.cfg.active_modules.runner:
            self.runner = Runner(targets=self.cfg.runner_targets)
            self._server_thread.called_runner.connect(self._on_web_runner)

        if self.cfg.active_modules.todo:
            self.todo = TodoList(todo_template_fname=self.cfg.todo_config.page_template,
                                 line_format=self.cfg.todo_config.line_format,
                                 link_classes=self.cfg.todo_config.link_classes)
            if t := self.cfg.todo_config.trello:
                self.todo.set_up_trello_watcher(api_key=t.key,
                                                api_token=t.token,
                                                board_name=t.board,
                                                list_name=t.list,
                                                interval_min=t.interval)
            if r := self.cfg.todo_config.redmine:
                self.todo.set_up_redmine_watcher(api_key=r.key,
                                                 base_url=r.url,
                                                 interval_min=r.interval)
            self._server_thread.called_todo.connect(self._on_web_todo)

    def _make_tray_menu(self) -> Qw.QMenu:
        tray_menu = Qw.QMenu()
        # add module specific menu items (as per availability)
        if self.counter:

            # don't connect actions directly to counter, after reloads the reference to
            # the counter is toast, and the menu items/clicks won't work anymore
            def on_count_plus():
                self.counter.increase()

            def on_count_minus():
                self.counter.decrease()

            tray_menu.addAction('Plus', on_count_plus)
            tray_menu.addAction('Minus', on_count_minus)
            tray_menu.addSeparator()

        if self.keep_awake:
            keepawake_actiongroup = Qg.QActionGroup(tray_menu)
            keepawake_actiongroup.setExclusionPolicy(
                Qg.QActionGroup.ExclusionPolicy.ExclusiveOptional)

            @Qc.Slot(bool)  # type: ignore
            def on_keepawake_toggle(checked:bool):
                if not self.keep_awake:
                    raise RuntimeError('self.keep_awake is not initialized')
                if not checked:
                    self.keep_awake.disable_all()
                else:
                    self.keep_awake.keep_awake()

            @Qc.Slot(bool)  # type: ignore
            def on_keeptickling_toggle(checked:bool):
                if not self.keep_awake:
                    raise RuntimeError('self.keep_awake is not initialized')
                if not checked:
                    self.keep_awake.disable_all()
                else:
                    self.keep_awake.keep_awake_tickling()

            keepawake_action = Qg.QAction("Keep Awake", parent=keepawake_actiongroup)
            keepawake_action.setCheckable(True)
            keepawake_action.toggled.connect(on_keepawake_toggle)
            tray_menu.addAction(keepawake_action)

            if self.keep_awake.is_tickling_available():
                keeptickling_action = Qg.QAction("Keep Awake, Tickling",
                                                 parent=keepawake_actiongroup)
                keeptickling_action.setCheckable(True)
                keeptickling_action.toggled.connect(on_keeptickling_toggle)
                tray_menu.addAction(keeptickling_action)

                self._keepawake_menuitem_for_external_toggling = keeptickling_action

            else:
                # if tickling is not available, doubleclicking the icon will use standard keepawake
                self._keepawake_menuitem_for_external_toggling = keepawake_action

            tray_menu.addSeparator()

        if self.denoiser:
            denoiser_action = Qg.QAction("Denoiser", tray_menu)
            denoiser_action.setCheckable(True)

            @Qc.Slot(bool)  # type: ignore
            def on_denoiser_toggle(checked:bool):
                if not self.denoiser:
                    raise RuntimeError('self.denoiser is not initialized')
                if checked:
                    self.denoiser.start()
                else:
                    self.denoiser.stop()

            denoiser_action.toggled.connect(on_denoiser_toggle)
            tray_menu.addAction(denoiser_action)
            tray_menu.addSeparator()
            # enable denoiser by default on startup:
            Qc.QTimer.singleShot(2000, denoiser_action.toggle)

        tray_menu.addAction('Reload Modules', self.reload_modules)
        tray_menu.addAction('Show', self.show_window)
        tray_menu.addAction('Quit', self.close)
        return tray_menu

    @Qc.Slot()  # type: ignore
    def refresh_logs(self):
        self.box_stderr.setPlainText('\n'.join(self.stream_redirector.std_err.get_reversed_lines()))
        self.box_stdout.setPlainText('\n'.join(self.stream_redirector.std_out.get_reversed_lines()))

    def _paint_counter_icon(self, icon:Qw.QSystemTrayIcon):
        if self.counter:
            if self.counter.current_count is None:
                text = None
            else:
                text = str(self.counter.current_count)
        else:
            text = 'ts'
        log.debug('painting counter icon')
        icon.setIcon(icons.make_counter_icon(text=text, size=self.TRAY_ICON_SIZE))

    def _make_tray_icon_counter(self, menu:Qw.QMenu):
        icon_counter = Qw.QSystemTrayIcon()
        icon_counter.activated.connect(self._on_tray_dbl_click)
        icon_counter.setContextMenu(menu)
        if self.counter:
            icon_counter.activated.connect(self._on_tray_middle_click)
        self._paint_counter_icon(icon_counter)
        return icon_counter

    def _paint_deskwatch_icon(self, icon:Qw.QSystemTrayIcon):
        if self.desktop_watcher:
            desktop_no = self.desktop_watcher.current_desktop
        else:
            desktop_no = None

        if self.keep_awake:
            keeping_awake = self.keep_awake.keeping_awake
            tickling = self.keep_awake.tickling
        else:
            keeping_awake = tickling = False

        log.debug('painting deskwatch icon')
        icon.setIcon(icons.make_desktop_icon(desktop_no=desktop_no,
                                             keep_awake=keeping_awake,
                                             tickler=tickling,
                                             size=self.TRAY_ICON_SIZE))

    def _make_tray_icon_deskwatch(self, menu:Qw.QMenu):
        icon_deskwatch = Qw.QSystemTrayIcon()
        icon_deskwatch.activated.connect(self._on_deskwatch_dbl_click)
        icon_deskwatch.setContextMenu(menu)
        self._paint_deskwatch_icon(icon_deskwatch)
        return icon_deskwatch

    @Qc.Slot(Qw.QSystemTrayIcon.ActivationReason)  # type: ignore
    def _on_tray_dbl_click(self, reason:Qw.QSystemTrayIcon.ActivationReason):
        if reason == Qw.QSystemTrayIcon.ActivationReason.DoubleClick:
            log.debug('tray double click, showing main window')
            self.show_window()

    @Qc.Slot(Qw.QSystemTrayIcon.ActivationReason)  # type: ignore
    def _on_deskwatch_dbl_click(self, reason:Qw.QSystemTrayIcon.ActivationReason):
        if not self.keep_awake or not self._keepawake_menuitem_for_external_toggling:
            raise RuntimeError('self.keep_awake not properly initialized')
        if reason == Qw.QSystemTrayIcon.ActivationReason.DoubleClick:
            log.debug('deskwatch tray double click, toggle keepawake')
            self._keepawake_menuitem_for_external_toggling.toggle()

    @Qc.Slot(Qw.QSystemTrayIcon.ActivationReason)  # type: ignore
    def _on_tray_middle_click(self, reason:Qw.QSystemTrayIcon.ActivationReason):
        if not self.counter:
            raise RuntimeError('self.counter not initialized')
        if reason == Qw.QSystemTrayIcon.ActivationReason.MiddleClick:
            log.debug('tray middle click, counter++')
            self.counter.increase()

    @Qc.Slot(int, int)  # type: ignore
    def _on_web_counter_change(self, msg_id:int, delta:int):
        log.debug('web: change counter by %s', delta)
        if not self.counter or not self._server_thread:
            raise RuntimeError('counter or server not initialized properly')
        self.counter.change_by(delta)
        self._server_thread.send_message(msg_id, str(self.counter.current_count))

    @Qc.Slot(int)  # type: ignore
    def _on_web_keepawake(self, msg_id:int):
        log.debug('web: keepawake toggle')
        if (not self.keep_awake
                or not self._server_thread
                or not self._keepawake_menuitem_for_external_toggling):
            raise RuntimeError('keepawake or server not initialized properly')
        self._keepawake_menuitem_for_external_toggling.toggle()
        is_on = self.keep_awake.keeping_awake or self.keep_awake.tickling
        self._server_thread.send_message(msg_id, 'on' if is_on else 'off')

    @Qc.Slot(int)  # type: ignore
    def _on_web_todo(self, msg_id:int):
        log.debug('web: todo list requested')
        if not self.todo or not self._server_thread:
            raise RuntimeError('todo or server not initialized properly')
        self._server_thread.send_message(msg_id, self.todo.get_items_html())

    @Qc.Slot(int, str, dict)  # type: ignore
    def _on_web_runner(self, msg_id:int, target_name:str, parameters:dict):
        """
        When a runner target was called in the web server, execute the target (if it can be found)
        and send a little message back to the web server to display/pass on.
        """
        log.debug('web: runner called: %s', target_name)
        if not self.runner or not self._server_thread:
            raise RuntimeError('runner or server not initialized properly')

        # get target details
        target = self.runner.get_target_details(target_name)
        if not target:
            msg = f'unknown target: {target_name}'

        else:
            # execute
            try:
                self.runner.run_target(target_name=target_name, parameters=parameters)
                msg = (f'executing "{target_name}"\n\n'
                       f'cmd: {target.cmd} {target.params}')
                if parameters:
                    msg += f'\nparams: {parameters}'

            except RuntimeError as ex:
                msg = (f'error running "{target_name}"\n'
                       f'cmd: {target.cmd} {target.params}\n'
                       f'params: {parameters}\n\n'
                       f'{ex}')

        # send back the message, the web server is waiting for it
        self._server_thread.send_message(msg_id, msg)

    @Qc.Slot(int)  # type: ignore
    def _on_counter_update(self, count:Optional[int]):
        if not self._tray_icon_counter:
            raise RuntimeError('counter tray icon missing')
        log.info('update counter: %s', count)
        self._paint_counter_icon(self._tray_icon_counter)

    @Qc.Slot(int)  # type: ignore
    def _on_desktop_changed(self, desktop_no:Optional[int]):
        if not self.desktop_watcher or not self._tray_icon_desktop:
            raise RuntimeError('self.desktop_watcher not properly initialized')
        log.info('desktop changed: %s', desktop_no)
        self._paint_deskwatch_icon(self._tray_icon_desktop)

    @Qc.Slot(int)  # type: ignore
    def _on_keepawake_changed(self, _):
        if not self.keep_awake or not self._tray_icon_desktop:
            raise RuntimeError('self.keep_awake not properly initialized')
        log.info('update keep awake: %s / tickler: %s',
                     self.keep_awake.keeping_awake, self.keep_awake.tickling)
        self._paint_deskwatch_icon(self._tray_icon_desktop)

    @Qc.Slot()  # type: ignore
    def show_window(self):
        """
        Show and un-minimize the main window.
        Un-Minimizing does nothing if window is/was not minimized.
        """
        self.show()
        self.showNormal()
        self.refresh_logs()

    @Qc.Slot()  # type: ignore
    def hide_window(self):
        """
        Hides the window, thereby removing its task bar icon.
        Note: needs a timer to work.
        """
        Qc.QTimer.singleShot(0, self.hide)

    def _on_closing(self):
        """
        All cleanup stuff.
        """
        if self._server_thread:
            self._server_thread.stop_server()
            self._server_thread.quit()
        log.info('Thank you for travelling with us today!')

    def close(self):
        """
        Need to show the window first to close it,
        hidden window's won't close normally.
        """
        self.show_window()
        super().close()

    def _dummy_icon(self):
        """
        """
        dummy_tray_icon = Qw.QSystemTrayIcon()
        dummy_tray_icon.setIcon(icons.dummy_icon())
        dummy_tray_icon.show()
        dummy_tray_icon.hide()

    def _tray_hack(self):
        """
        Display a dummy icon for a quick while.

        QT seems to have the habit of messing up tray icons, hiding some of other programs when
        adding own icons.

        By adding a dummy icon and then removing it, Windows re-sorts the tray, annd all is fine
        """
        Qc.QTimer.singleShot(2000, self._dummy_icon)

    def changeEvent(self, e):
        """
        Captures the minimize event to also hide the window from tray.
        """
        if (e.type() == Qc.QEvent.Type.WindowStateChange
                and self.windowState() & Qc.Qt.WindowState.WindowMinimized):
            self.hide_window()
        super().changeEvent(e)

    def closeEvent(self, e):
        self._on_closing()  # execute cleanup code before closing
        super().closeEvent(e)
