#!python3
# coding: utf-8
import logging
import queue
import threading
import time
import os
import ctypes
import socket
from typing import Optional, Callable, Generator
import requests
import bottle
from PySide6 import QtCore as Qc
from html_templates import HtmlTemplateCfg
from server_webroutes import make_get_callback, make_options_callback, make_put_callback

log = logging.getLogger(__name__)


def check_if_socket_is_free(host:str, port:int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    try:
        s.bind((host, port))
        is_available = True
    except OSError:
        is_available = False
    finally:
        s.close()

    return is_available


def gen_message_id() -> Generator[int, None, None]:
    current_id = 0
    lock = threading.Lock()
    while True:
        with lock:
            current_id += 1
            yield current_id


class EnableCors:
    """
    Bottle Plugin, which enables CORS on all our responses.
    """
    name = 'enable_cors'
    api = 2

    def apply(self, callback, _):  # route is unused

        def _enable_cors(*args, **kwargs):
            # set CORS headers
            bottle.response.headers['Access-Control-Allow-Origin'] = '*'
            bottle.response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, OPTIONS'
            bottle.response.headers['Access-Control-Allow-Headers'] = \
                'Origin, Accept, Content-Type, X-Requested-With, X-CSRF-Token'

            return callback(*args, **kwargs)

        return _enable_cors


class WebServer(Qc.QObject):
    """
    The tiny web server that'll catch our commands from god knows where.

    This server is later running in its own QThread, which allows sending signals to
    the main application.
    This is necessary, as regular callbacks cause that the main window's events won't
    be processed, causing all kinds of weird issues.
    The responses from our main window are passed in using a (thread-safe) message
    queue (queue.Queue), which is used to push back data here.
    Make sure to triple-check all code using it, as this will block either thread
    if not implemented properly.
    """
    called_runner = Qc.Signal(int, str, dict)
    called_keepawake = Qc.Signal(int)
    called_count_change = Qc.Signal(int, int)
    called_todo = Qc.Signal(int)

    server_stopped = Qc.Signal()

    def __init__(self, host:str, port:int, parent=None):
        """Initialize, create callbacks, define routes..."""
        super().__init__(parent)

        self.bottle_app:bottle.Bottle = bottle.Bottle()
        self.thread_id:Optional[int] = None
        self.host:str = host
        self.port:int = port
        self.msg_dict:dict[int, str] = {}
        self.msg_dict_lock = threading.Lock()
        self.msg_id = gen_message_id()
        self.message_queue:queue.Queue = queue.Queue()

        # add routes
        self.add_root_route()
        self.add_admin_routes()

    def add_root_route(self) -> None:
        """
        Adds the overview page
        """

        @self.bottle_app.route('/')
        def overview():
            return self.make_basic_response('it works!')

    def add_admin_routes(self) -> None:
        """
        Adds routes for check and shutdown.
        """

        @self.bottle_app.route('/trayserver/__check')
        def test_server():
            return self.make_basic_response('it works!')

        @self.bottle_app.route('/trayserver/__stopserver')
        def stopserver():
            """
            from here:
            https://stackoverflow.com/questions/59893782/how-to-exit-cleanly-from-flask-and-waitress-running-as-a-windows-pywin32-servi
            """
            rv = ctypes.pythonapi.PyThreadState_SetAsyncExc(
                self.thread_id, ctypes.py_object(SystemExit))
            if rv > 1:
                ctypes.pythonapi.PyThreadState_SetAsyncExc(self.thread_id, 0)
                print('could not raise systemexit for the thread...')

    def add_runner_routes(self) -> None:
        """
        Adds routes for calling runners.
        """

        @self.bottle_app.route('/trayserver/runner/<run_target:re:.+>')
        def runner(run_target):
            parameters = dict(bottle.request.query.items())  # @UndefinedVariable
            log.debug('target=%s, params=%s', run_target, parameters)
            msg_id = next(self.msg_id)
            self.called_runner.emit(msg_id, run_target, parameters)
            return self.make_basic_response(self._get_msg_from_queue(msg_id))

        @self.bottle_app.route('/trayserver/runlink/<run_target:re:.+>')
        def run_autoclose(run_target):
            parameters = dict(bottle.request.query.items())  # @UndefinedVariable
            log.debug('target=%s, params=%s', run_target, parameters)
            msg_id = next(self.msg_id)
            self.called_runner.emit(msg_id, run_target, parameters)
            return self.make_self_destruct_response(self._get_msg_from_queue(msg_id))

    def add_todo_route(self) -> None:
        """
        Adds the todo page.
        """

        @self.bottle_app.route('/trayserver/todo')
        def todo():
            msg_id = next(self.msg_id)
            self.called_todo.emit(msg_id)
            return self._get_msg_from_queue(msg_id)

    def add_keepawake_route(self) -> None:
        """
        Adds the todo page.
        """

        @self.bottle_app.route('/trayserver/keepawake')
        def keepawake():
            msg_id = next(self.msg_id)
            self.called_keepawake.emit(msg_id)
            return self.make_basic_response(self._get_msg_from_queue(msg_id))

    def add_counter_routes(self) -> None:
        """
        Adds the counter plus/minus endpoints.
        """

        @self.bottle_app.route('/trayserver/count_plus')
        def count_plus():
            msg_id = next(self.msg_id)
            self.called_count_change.emit(msg_id, 1)
            return self.make_basic_response(self._get_msg_from_queue(msg_id))

        @self.bottle_app.route('/trayserver/count_minus')
        def count_minus():
            msg_id = next(self.msg_id)
            self.called_count_change.emit(msg_id, -1)
            return self.make_basic_response(self._get_msg_from_queue(msg_id))

    def add_html_template(self, tpl:HtmlTemplateCfg):

        def make_callback(tpl:HtmlTemplateCfg) -> Callable:

            def cb(whereto):
                try:
                    content = tpl.fill_template(whereto.split('/'))
                except ValueError as verr:
                    content = ('An error occurred while generating the content.\n\n'
                               +str(verr) + '\n\n'
                               +tpl.help_text()
                               )
                    content = '<pre>' + content + '</pre>'
                return content

            return cb

        self.bottle_app.route(path=tpl.base_url + '/<whereto:re:.*>',
                              callback=make_callback(tpl))

    def add_websrv_routes(self, routes:dict[str, str]):
        """
        Adds routes for static file webserving + dummy WebDav for TiddlyWiki files.
        """

        for route, path in routes.items():
            if not route.startswith('/'):
                route = '/' + route
            while route.endswith('/'):
                route = route[:-1]
            path = os.path.normpath(os.path.expanduser(path))

            if not os.path.exists(path):
                log.warning('Path for static route "%s" not found: "%s"', route, path)
                # we'll still add the route, though, path may point to removable drive

            log.debug('Adding static route: "%s" -> "%s"', route, path)

            self.bottle_app.route(path=[route, route + '/<whereto:re:.*>'],
                                  method='GET',
                                  callback=make_get_callback(path, route))
            self.bottle_app.route(path=[route, route + '/<_:re:.*>'],
                                  method='OPTIONS',
                                  callback=make_options_callback())
            self.bottle_app.route(path=route + '/<whereto:re:.+>',
                                  method='PUT',
                                  callback=make_put_callback(path))

    def _put_msg(self, msg_id:int, msg:str):
        """
        Puts a message with a given ID into it. Thread-safe.
        """
        with self.msg_dict_lock:
            self.msg_dict[msg_id] = msg

    def _has_msg(self, msg_id:int) -> bool:
        """
        Checks if a given message ID can be found in our messag dict. Thread-safe.
        """
        with self.msg_dict_lock:
            return msg_id in self.msg_dict

    def _get_msg(self, msg_id:int) -> str:
        """
        Retrieves a message with a given ID from our message dict.
        Also checks if the message dict is suspiciously large, and prints a warning.
        (in such a case, check the implementation, something sends messages then but does not
         pick the result up).

        Raises KeyError if the message cannot be found.
        """
        with self.msg_dict_lock:
            m = self.msg_dict[msg_id]
            del self.msg_dict[msg_id]
            if l := len(self.msg_dict) > 3:
                # usually things run quite cozy, so >1 message might indicate a hiccup of some kind
                # if >3 something got seriously stuck, which may indicate comm.issues
                log.warning('messages in queue now: %s', l)
                for m_id, m_txt in self.msg_dict.items():
                    log.debug(' - %s: %s', m_id, repr(m_txt))
            return m

    def _unqueue_all_messages(self):
        """
        Retrieves all messages from the message queue and puts them into the messages dict.

        Raises queue.Empty if there is no message (after waiting for a few seconds for messages
        to come).
        """
        received = self.message_queue.get(timeout=10)
        log.debug('received message: %s', received)
        self.message_queue.task_done()
        self._put_msg(msg_id=received[0], msg=received[1])

        while not self.message_queue.empty():
            # no block here, whe know there's more
            received = self.message_queue.get(block=False)
            log.debug('received message: %s', received)
            self.message_queue.task_done()
            self._put_msg(msg_id=received[0], msg=received[1])

    def _get_msg_from_queue(self, msg_id:int) -> str:
        """
        Attempts to fetch the message with the given ID from the message queue.

        If the message is not already available, this method tries to fetch all outstanding
        messages.

        In case the requested message is still not available then, a few retries are performed.
        Returns an empty message (str) in such a case.
        """

        log.debug('receiving message (expecting %s)', msg_id)

        tries = 3
        while tries > 0:
            try:
                if self._has_msg(msg_id):
                    # message may have come meanwhile (esp. when this is not try #1 or messages
                    # are sent very fast) .. let's check first
                    return self._get_msg(msg_id)

                self._unqueue_all_messages()
                return self._get_msg(msg_id)

            except KeyError:
                if tries > 0:
                    time.sleep(1)

                else:
                    log.warning('received messages, but not the right one')

            except queue.Empty:
                if tries > 0:
                    time.sleep(1)

                else:
                    log.warning('no message received')

            finally:
                tries -= 1

        return ''

    def make_basic_response(self, text:str) -> str:
        text = str(text).replace('\n', '<br/>')

        return f'<html><head/><body>{text}</body></html>'

    def make_self_destruct_response(self, text:str) -> str:
        """
        Pretty much the basic response, but adding a JS code snippet that auto-closes the
        browser window after 10 seconds.
        """
        text = text.replace('\n', '<br/>')

        return ('<html><head><script>'
                'function autoClose(){setTimeout(function(){window.close();},10000);}'
                '</script></head>'
                f'<body onload="autoClose()">{text}<br/><br/>Closing in 10 seconds.</body></html>')

    @Qc.Slot()
    def start_server(self):
        if not self.port or not self.host:
            raise RuntimeError('missing host and/or port;'
                               ' server may not have been properly initialized')

        if not check_if_socket_is_free(self.host, self.port):
            log.error('Unable to bind to socket: %s:%s', self.host, self.port)
            raise RuntimeError(f'socket not available: {self.host}:{self.port}')

        log.info('starting web server')

        bottle.debug(True)
        self.bottle_app.install(EnableCors())

        # Here's where things got tricky:
        # using the wsgiref server has shown a blocking issue with Google Chrome: whenever any URL
        # was loaded from Chrome, the server would block all other connections, except the ones from
        # the previous Chrome tab.
        # This would continue indefinitely, until someone refreshed or repeated the same call from
        # Chrome.
        # After trying several things, of which nothing worked, I switched the server to waitress
        # which does not have this issue.

        # Since there is no way to shut down waitress gracefully, you'll need to terminate this
        # thread dirty to quit the application.

        self.thread_id = threading.get_ident()
        try:
            self.bottle_app.run(server='waitress',  # pip install waitress
                                host=self.host,
                                port=self.port)

        finally:
            log.info('stopped web server')
            self.thread_id = None
            self.server_stopped.emit()


class ServerThread(Qc.QThread):
    """
    Do not initialize directly, use ServerThread.create_webserver(..) instead !

    Also, connect to this object's signals, not to the server ones.
    This object will connect signals appropriately and only after the server is configured
    properly; also: more convenient.
    """
    ready_for_server_start = Qc.Signal()
    server_stopped = Qc.Signal()

    called_runner = Qc.Signal(int, str, dict)
    called_count_change = Qc.Signal(int, int)
    called_keepawake = Qc.Signal(int)
    called_todo = Qc.Signal(int)

    def __init__(self,
                 add_runner:bool,
                 add_keepawake:bool,
                 add_todo:bool,
                 add_counter:bool,
                 html_templates:list[HtmlTemplateCfg],
                 websrv_routes:dict[str, str],
                 port:int,
                 host:str='localhost',
                 parent=None):

        super().__init__(parent)

        if not port or not host:
            raise ValueError('both port and host must be provided')
        if not 0 < port < 65536:
            raise ValueError('invalid port: ' + str(port))

        self.host:Optional[str] = host
        self.port:Optional[int] = port
        self.server:Optional[WebServer] = WebServer(host=host, port=port)

        if add_counter:
            self.server.add_counter_routes()
            self.server.called_count_change.connect(self.called_count_change)
        if add_keepawake:
            self.server.add_keepawake_route()
            self.server.called_keepawake.connect(self.called_keepawake)
        if add_runner:
            self.server.add_runner_routes()
            self.server.called_runner.connect(self.called_runner)
        if add_todo:
            self.server.add_todo_route()
            self.server.called_todo.connect(self.called_todo)
        if html_templates:
            for template in html_templates:
                self.server.add_html_template(template)
        if websrv_routes:
            self.server.add_websrv_routes(websrv_routes)
        self.server.moveToThread(self)

    @Qc.Slot()
    def start_server(self):
        """
        As signals are pretty thread-safe, and the start_server function is blocking until the
        server shuts down, we'll use a signal to start the web server.
        """
        self.ready_for_server_start.connect(self.server.start_server)
        self.ready_for_server_start.emit()

    def stop_server(self):
        """
        Call the stop server URL and wait for the stop signal to come in.

        via:
        https://stackoverflow.com/questions/31358646/qt5-how-to-wait-for-a-signal-in-a-thread
        """
        if not self.server or self.server.thread_id is None:
            # never started or currently not running
            return

        # set a timeout for which to wait for the server to shutdown
        timeout_seconds = 15
        timeout_timer = Qc.QTimer()
        timeout_timer.setSingleShot(True)
        eventloop = Qc.QEventLoop()

        # connect both server shutdown and our timer to a local eventloop, and start
        timeout_timer.timeout.connect(eventloop.quit)
        self.server.server_stopped.connect(eventloop.quit)

        timeout_timer.start(timeout_seconds * 1000)
        requests.request('GET',
                         f'http://{self.host}:{self.port}/trayserver/__stopserver',
                         timeout=timeout_seconds)
        eventloop.exec()

        # once done, wave the server goodbye
        self.server = None

    def test_server(self) -> str:
        response = requests.request('GET',
                                    f'http://{self.host}:{self.port}/trayserver/__check',
                                    timeout=30)
        if not response.ok:
            return f'Test failed ({response.status_code}): {response.text}'

        return response.text

    def send_message(self, msg_id:int, msg:str):
        if not self.server or self.server.thread_id is None:
            # never started or currently not running
            log.warning('attempted to send message to non-running server: %s', msg)
            return

        self.server.message_queue.put_nowait((msg_id, msg))
