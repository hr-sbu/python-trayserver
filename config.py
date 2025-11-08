#!python3
# coding: utf-8
"""
Encapsulates the whole trayserver configuration as an object, making it much more convenient
to work with.

Basically, all this does is translating the config file into objects.
"""
import os
import configparser
import logging
from typing import Optional, NamedTuple
from enum import StrEnum
from html_templates import HtmlTemplateCfg

log = logging.getLogger(__name__)


class Section(StrEnum):
    GENERAL = 'General'
    COUNTER = 'Counter'
    DESKTOP_WATCHER = 'Desktop Watcher'
    DENOISER = 'Denoiser'
    RUNNER = 'Runner'
    TODO = 'ToDo'
    KEEPAWAKE = 'Keep Awake'
    HTML_TPLS = 'HTML Templates'
    WEBSRV_ROUTES = 'Webserver Routes'


class Key(StrEnum):
    HOST = 'Host'
    PORT = 'Port'
    ACTIVE = 'Active'
    INTERVAL = 'Interval'
    TODO_TEMPLATE = 'Todo_Template'
    LINE_FORMAT = 'Line_Format'
    LINK_CLASSES = 'Link_Classes'
    TRELLO_APIKEY = 'Trello_ApiKey'
    TRELLO_APITOKEN = 'Trello_ApiToken'
    TRELLO_BOARDNAME = 'Trello_Boardname'
    TRELLO_LISTNAME = 'Trello_Listname'
    TRELLO_INTERVAL = 'Trello_Interval'
    REDMINE_APIKEY = 'Redmine_ApiKey'
    REDMINE_BASEURL = 'Redmine_BaseUrl'
    REDMINE_INTERVAL = 'Redmine_Interval'
    STORE_FNAME = 'Storage Filename'


class ActiveModules(NamedTuple):
    counter:bool
    desktop_watcher:bool
    runner:bool
    todo:bool
    denoiser:bool
    keep_awake:bool
    html_templates:bool
    websrv_routes:bool


class RunTarget(NamedTuple):
    name:str
    cmd:str
    params:str


class TrelloTodo(NamedTuple):
    key:str
    token:str
    board:str
    list:str
    interval:int


class RedmineTodo(NamedTuple):
    key:str
    url:str
    interval:int


class TodoConfig(NamedTuple):
    page_template:Optional[str]
    line_format:Optional[str]
    link_classes:list[str]
    trello:Optional[TrelloTodo]
    redmine:Optional[RedmineTodo]


class KeepawakeConfig(NamedTuple):
    tickle_interval:Optional[int]


class DenoiserConfig(NamedTuple):
    denoise_interval:int


class CounterConfig(NamedTuple):
    count_storage_fname:Optional[str]


class WebServerConfig(NamedTuple):
    host:str
    port:int


class Config:

    def __init__(self, cfg_fname:str):
        self.cfg_fname:str = cfg_fname

        self._cfg = configparser.ConfigParser(interpolation=None)

        self._active_modules:Optional[ActiveModules] = None
        self._runner_targets:Optional[list[RunTarget]] = None
        self._todo_config:Optional[TodoConfig] = None
        self._keepawake_config:Optional[KeepawakeConfig] = None
        self._denoiser_config:Optional[DenoiserConfig] = None
        self._counter_config:Optional[CounterConfig] = None
        self._html_tempates:Optional[list[HtmlTemplateCfg]] = None
        self._webserver_config:Optional[WebServerConfig] = None

        self.reload()

    @property
    def active_modules(self) -> ActiveModules:
        if not self._active_modules:
            if Section.GENERAL in self._cfg:
                modules = {s.strip().lower()
                           for s in self._cfg[Section.GENERAL][Key.ACTIVE].split(',')}
            else:
                modules = set()

            self._active_modules = ActiveModules(
                counter=Section.COUNTER.lower() in modules,
                desktop_watcher=Section.DESKTOP_WATCHER.lower() in modules,
                runner=Section.RUNNER.lower() in modules,
                todo=Section.TODO.lower() in modules,
                denoiser=Section.DENOISER.lower() in modules,
                keep_awake=Section.KEEPAWAKE.lower() in modules,
                html_templates=Section.HTML_TPLS.lower() in modules,
                websrv_routes=Section.WEBSRV_ROUTES.lower() in modules)
            log.debug('active modules: %s', self._active_modules)
        return self._active_modules

    @property
    def runner_targets(self) -> list[RunTarget]:
        if not self._runner_targets:
            result = []
            if Section.RUNNER in self._cfg:
                for name, target in self._cfg[Section.RUNNER].items():
                    cmd, _, params = target.partition(';')
                    result.append(RunTarget(name=name,
                                            cmd=os.path.expanduser(cmd),
                                            params=params))
            self._runner_targets = result
        return self._runner_targets

    @property
    def todo_config(self) -> TodoConfig:
        if not self._todo_config:
            cfg_trello = cfg_redmine = template_fname = line_format = link_classes = None
            if Section.TODO in self._cfg:
                if all(k in self._cfg[Section.TODO] for k in (Key.TRELLO_APIKEY,
                                                              Key.TRELLO_APITOKEN,
                                                              Key.TRELLO_BOARDNAME,
                                                              Key.TRELLO_LISTNAME,
                                                              Key.TRELLO_INTERVAL)):
                    # only accept the config if all config data is provided
                    cfg_trello = TrelloTodo(
                        key=self._cfg.get(Section.TODO, Key.TRELLO_APIKEY),
                        token=self._cfg.get(Section.TODO, Key.TRELLO_APITOKEN),
                        board=self._cfg.get(Section.TODO, Key.TRELLO_BOARDNAME),
                        list=self._cfg.get(Section.TODO, Key.TRELLO_LISTNAME),
                        interval=self._cfg.getint(Section.TODO, Key.TRELLO_INTERVAL))

                if all(k in self._cfg[Section.TODO] for k in (Key.REDMINE_APIKEY,
                                                              Key.REDMINE_BASEURL,
                                                              Key.REDMINE_INTERVAL)):
                    # same here, only accept config if it is complete
                    cfg_redmine = RedmineTodo(
                        key=self._cfg.get(Section.TODO, Key.REDMINE_APIKEY),
                        url=self._cfg.get(Section.TODO, Key.REDMINE_BASEURL),
                        interval=self._cfg.getint(Section.TODO, Key.REDMINE_INTERVAL))
                template_fname = self._cfg[Section.TODO].get(Key.TODO_TEMPLATE)
                if template_fname:
                    template_fname = os.path.expanduser(template_fname)
                line_format = self._cfg[Section.TODO].get(Key.LINE_FORMAT)
                link_classes = self._cfg[Section.TODO].get(Key.LINK_CLASSES)

            if link_classes:
                classes_lst = [c.strip() for c in link_classes.split(' ')]
            else:
                classes_lst = []

            self._todo_config = TodoConfig(
                trello=cfg_trello,
                redmine=cfg_redmine,
                page_template=template_fname,
                line_format=line_format,
                link_classes=classes_lst
                )

        return self._todo_config

    @property
    def keepawake_config(self) -> KeepawakeConfig:
        if not self._keepawake_config:
            if Section.KEEPAWAKE in self._cfg:
                interval = self._cfg.getint(Section.KEEPAWAKE, Key.INTERVAL)
            else:
                interval = None  # None = no tickling
            self._keepawake_config = KeepawakeConfig(tickle_interval=interval)

        return self._keepawake_config

    @property
    def denoiser_config(self) -> DenoiserConfig:
        if not self._denoiser_config:
            if Section.DENOISER in self._cfg:
                interval = self._cfg.getint(Section.DENOISER, Key.INTERVAL)
            else:
                interval = 10  # use default: 10 minutes between denoising
            self._denoiser_config = DenoiserConfig(denoise_interval=interval)

        return self._denoiser_config

    @property
    def counter_config(self) -> CounterConfig:
        if not self._counter_config:
            if Section.COUNTER in self._cfg:
                fname = self._cfg.get(Section.COUNTER, Key.STORE_FNAME)
                fname = os.path.expanduser(fname)
            else:
                fname = None
            self._counter_config = CounterConfig(count_storage_fname=fname)

        return self._counter_config

    @property
    def html_template_configs(self) -> list[HtmlTemplateCfg]:
        if not self._html_tempates:
            configs = []
            if Section.HTML_TPLS in self._cfg:
                for fname in self._cfg[Section.HTML_TPLS].values():
                    configs.append(HtmlTemplateCfg(os.path.expanduser(fname)))

            self._html_tempates = configs

        return self._html_tempates

    @property
    def webserver_config(self) -> WebServerConfig:
        if not self._webserver_config:
            if not (Section.GENERAL in self._cfg
                    and Key.HOST in self._cfg[Section.GENERAL]
                    and Key.PORT in self._cfg[Section.GENERAL]):
                raise RuntimeError('web server config data is missing!')

            host = self._cfg.get(Section.GENERAL, Key.HOST)
            port = self._cfg.getint(Section.GENERAL, Key.PORT)
            self._webserver_config = WebServerConfig(host=host, port=port)

        return self._webserver_config

    @property
    def websrv_routes(self) -> dict[str, str]:
        result:dict[str, str] = {}
        if Section.WEBSRV_ROUTES in self._cfg:
            result.update(self._cfg[Section.WEBSRV_ROUTES].items())
        return result

    def reload(self):
        if not self.cfg_fname:
            raise RuntimeError('config filename not set')
        if not os.path.exists(self.cfg_fname):
            raise FileNotFoundError('config file not found')

        # remove all cached data
        self._active_modules = None
        self._runner_targets = None
        self._todo_config = None
        self._keepawake_config = None
        self._denoiser_config = None
        self._counter_config = None
        self._html_tempates = None

        # re-read the config-file
        log.debug('reading config from %s', self.cfg_fname)
        self._cfg.read(self.cfg_fname, encoding='utf8')


SAMPLE_CFG_FILE = fr"""[{Section.GENERAL}]
; available modules are:
; (* = activates web server)
;  - {Section.COUNTER} *
;  - {Section.DESKTOP_WATCHER}
;  - {Section.RUNNER} *
;  - {Section.TODO} *
;  - {Section.DENOISER}
;  - {Section.KEEPAWAKE} *
;  - {Section.HTML_TPLS} *
;  - {Section.WEBSRV_ROUTES} *
{Key.ACTIVE} = {Section.COUNTER}, {Section.DESKTOP_WATCHER}, {Section.RUNNER}, {Section.TODO}, {Section.DENOISER}, {Section.KEEPAWAKE}, {Section.HTML_TPLS}, {Section.WEBSRV_ROUTES}

; host name and port on which the web server shall listen
{Key.HOST} = localhost
{Key.PORT} = 80

[{Section.RUNNER}]
; format is: name = cmd;params
;
;  name   = runner target name (is used in the URL, avoid spaces and special characters)
;           note: names are case insensitive
;  cmd    = command line to call
;           you can use ~ for your home directory
;  params = parameters to pass (everything after the first ; is treated as parameter)
;           can be omitted
;
; You can use {{...}} in parameters, which will pass on equally named parameters in the URL
; (e.g. .../runner/shutdown?seconds=15) to the actual system call.
; Missing parameters will cause an error message to be returned by the server.
; If you need to pass literal {{ or }} to the application, use double brackets: {{{{ or }}}}

shutdown_in = shutdown;-s -f -t {{seconds}}
timer = ~\Apps\Batches\timer.cmd


[{Section.COUNTER}]
; where to store the counter for today
; (will load from here if re-starting trayserver on the same day again)
{Key.STORE_FNAME} = ~\Appdata\Local\Temp\trayserver_counter.dat


[{Section.DENOISER}]
; time in minutes between power settings changes
{Key.INTERVAL} = 10


[{Section.KEEPAWAKE}]
; time in seconds between virtual key presses, when tickling is on; set do 0 to disable tickling
{Key.INTERVAL} = 60


[{Section.TODO}]
; specify the page template here
; this is basically a HTML page, where you add the placeholder {{list_items}} into an HTML list
; as you see fit.
; specify a format string containing {{line}}, which will be used for each todo list item.
; optionally you can specify link classes that will be added to the <a> tags
{Key.TODO_TEMPLATE}    = todo.template
{Key.LINE_FORMAT}      = <li>{{line}}</li>
{Key.LINK_CLASSES}     = tasklink

; if all is given: fetch all cards from a given Trello board and put on the ToDo list
; interval (in minutes) = minimum time between calls to Trello (in between, cached results are
;                         presented)
{Key.TRELLO_APIKEY}    = xxx
{Key.TRELLO_APITOKEN}  = xxx
{Key.TRELLO_BOARDNAME} = My Board
{Key.TRELLO_LISTNAME}  = Stuff To Do
{Key.TRELLO_INTERVAL}  = 20

; if all is given: fetch all assigned tickets and put them on the list
; interval (in minutes) = min. time between calls to Redmine (otherwise cached data is returned)
{Key.REDMINE_APIKEY}   = xxx
{Key.REDMINE_BASEURL}  = xxx
{Key.REDMINE_INTERVAL} = 10


[{Section.HTML_TPLS}]
; enter file names of HTML template configuration files
; use --samplehtmlconfig to create a sample file with instructions for it
; use XXX = filename, where XXX can be anything, it's ignored mostly
My Template Config = my_template.cfg

[{Section.WEBSRV_ROUTES}]
; serves directories via HTTP server. Use index.html files for indexes, otherwise directories
; will be shown.
; includes simple WebDav functionality to allow saving of TiddlyWikis 
; each entry is <web route> = <root directory for this route>
; e.g. wikis/somesubdir = ~/myTiddlyWikis
 
"""
