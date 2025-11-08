#!python3
# coding: utf-8
"""
Reads HTML Template configurations, parses it, and provides the facilities to put in parameter
values, and get back the filled template.

Which, in turn, is used in our web server to show whatever the template wants to be.
"""
import os
import configparser
import logging
from enum import StrEnum
from typing import Optional, Sequence
import str_fmt_helper

log = logging.getLogger(__name__)


class Section(StrEnum):
    SITE_TEMPLATE = 'Site Template'
    URL_PARAMS = 'URL Parameters'
    TPL_FILL_INS = 'Template Fill Ins'


class Key(StrEnum):
    BASE_URL = 'BaseUrl'
    TPL_FNAME = 'TemplateFile'


class ParamType(StrEnum):
    REQUIRED = 'required'
    OPTIONAL_SKIP = 'optional_skip'
    OPTIONAL_ELSE = 'optional_else'
    OPTIONAL_EMPTY = 'optional_empty'
    ENUM = 'enum'


class Param:
    """
    Base class for all template parameters, which are transported (&transformed) from URL to
    the template.

    PARAM_SEPARATOR    - separates URL parameters
    VALUE_PLACEHOLDER  - placeholder for where to put the value
    ENUM_SEPARATOR     - separates enum parameter names and values (e.g. the '=' in
                                                                    prod = my.prod.url)
    PARAM_RAW_SUFFIX   - can be added to a placeholder within the template to get a param's url
                         value (i.e. the actual string passed via the URL, not the transformed
                         value that's inserted into the template)
    """
    PARAM_SEPARATOR = '|'
    VALUE_PLACEHOLDER = '%%'
    ENUM_SEPARATOR = '='
    PARAM_RAW_SUFFIX = '__urlparm'

    def __init__(self, name:str, param_type:ParamType):
        self.name:str = name
        self.param_type:ParamType = param_type

    def get_value(self, in_value:Optional[str]) -> str:
        raise NotImplementedError('use any of the subclasses instead!')

    def get_help(self) -> str:
        raise NotImplementedError('use any of the subclasses instead!')

    def __str__(self) -> str:
        return (f'{self.__class__.__name__}(name="{self.name}",'
                ' param_type=ParamType.{self.param_type.name})')


class RequiredParam(Param):

    def __init__(self, name:str, args:Sequence[str]):
        super().__init__(name, ParamType.REQUIRED)
        if len(args) != 1:
            raise ValueError('required parameters require 1 argument')
        self.out_base = args[0]

    def get_value(self, in_value:Optional[str]) -> str:
        if not in_value:
            raise ValueError(f'value for "{self.name}" is missing, but required')
        return self.out_base.replace(self.VALUE_PLACEHOLDER, in_value)

    def get_help(self) -> str:
        return f'{self.name}: required'

    def __str__(self) -> str:
        return super().__str__() + f'<out_base="{self.out_base}">'


class OptionalEmptyParam(Param):

    def __init__(self, name:str, args:Sequence[str]):
        super().__init__(name, ParamType.OPTIONAL_EMPTY)
        if len(args) != 1:
            raise ValueError('optional/else parameters require 1 arguments')
        self.out_base = args[0]

    def get_value(self, in_value:Optional[str]) -> str:
        if not in_value:
            in_value = ''
        return self.out_base.replace(self.VALUE_PLACEHOLDER, in_value)

    def get_help(self) -> str:
        return f'{self.name}: optional (can be empty)'

    def __str__(self) -> str:
        return super().__str__() + f'<out_base="{self.out_base}">'


class OptionalElseParam(Param):

    def __init__(self, name:str, args:Sequence[str]):
        super().__init__(name, ParamType.OPTIONAL_ELSE)
        if len(args) != 2:
            raise ValueError('optional/else parameters require 2 arguments')
        self.out_base = args[0]
        self.out_default = args[1]

    def get_value(self, in_value:Optional[str]) -> str:
        if not in_value:
            return self.out_default
        return self.out_base.replace(self.VALUE_PLACEHOLDER, in_value)

    def get_help(self) -> str:
        return f'{self.name}: optional (fallback to "{self.out_default}")'

    def __str__(self) -> str:
        return super().__str__() + f'<out_base="{self.out_base}", out_default="{self.out_default}">'


class OptionalSkipParam(Param):

    def __init__(self, name:str, args:Sequence[str]):
        super().__init__(name, ParamType.OPTIONAL_SKIP)
        if len(args) != 1:
            raise ValueError('optional/skip parameters require 1 argument')
        self.out_base = args[0]

    def get_value(self, in_value:Optional[str]) -> str:
        if in_value:
            return self.out_base.replace(self.VALUE_PLACEHOLDER, in_value)
        return ''

    def get_help(self) -> str:
        return f'{self.name}: optional (can be empty)'

    def __str__(self) -> str:
        return super().__str__() + f'<out_base="{self.out_base}">'


class EnumParam(Param):

    def __init__(self, name:str, args:Sequence[str]):
        super().__init__(name, ParamType.ENUM)
        if len(args) < 1:
            raise ValueError('enum parameters require at least 1 argument')

        self.enum_to_value:dict[str, str] = dict()
        self.default_value:Optional[str] = None

        for arg in args:
            parts = arg.split(self.ENUM_SEPARATOR, 1)
            if len(parts) == 1:
                if self.default_value is not None:
                    raise ValueError('cannot have more than 1 default value')
                self.default_value = parts[0].strip()
            else:
                self.enum_to_value[parts[0].strip()] = parts[1].strip()

    def get_value(self, in_value:Optional[str]) -> str:
        if not in_value or in_value not in self.enum_to_value:
            if self.default_value is None:
                raise ValueError(f'input value ("{in_value}") not part of enum,'
                                 ' and no default was provided')
            return self.default_value

        return self.enum_to_value[in_value]

    def get_help(self) -> str:
        return (f'{self.name}:'
                +"(optional )" if self.default_value is not None else ""
                +' any of these: '
                +', '.join(f'"{v}"' for v in sorted(self.enum_to_value.keys()))
                )

    def __str__(self) -> str:
        return (super().__str__()
                +f'<enum_to_value="{self.enum_to_value}", default_value="{self.default_value}">')


def param_from_argument_str(arg_str:str) -> Param:
    parts = arg_str.split(Param.PARAM_SEPARATOR)

    param_name = parts.pop(0).strip()
    param_type = parts.pop(0).strip()
    param_args = [s.strip() for s in parts]

    # convert to correct type and return the matching class
    param_type = ParamType(param_type)
    if param_type == ParamType.REQUIRED:
        return RequiredParam(param_name, param_args)
    if param_type == ParamType.OPTIONAL_SKIP:
        return OptionalSkipParam(param_name, param_args)
    if param_type == ParamType.OPTIONAL_ELSE:
        return OptionalElseParam(param_name, param_args)
    if param_type == ParamType.OPTIONAL_EMPTY:
        return OptionalEmptyParam(param_name, param_args)
    if param_type == ParamType.ENUM:
        return EnumParam(param_name, param_args)
    raise RuntimeError(f'unknown param type: {param_type}')


class HtmlTemplateCfg:

    def __init__(self, config_fname:str):
        if not config_fname:
            raise ValueError('config filename missing')
        if not os.path.exists(config_fname):
            raise FileNotFoundError(f'config file not found: {config_fname}')

        log.debug('reading config file: %s', config_fname)
        self._cfg = configparser.ConfigParser(interpolation=None)
        self._cfg.read(config_fname, encoding='utf8')

        # read the basics
        self.base_url:str = self._cfg.get(Section.SITE_TEMPLATE, Key.BASE_URL)
        self.template:str = self.read_template()
        self.fill_ins:dict[str, str] = self.read_fillins()
        self.params:list[Param] = self.read_params()

        # make base_url fit
        if not self.base_url.startswith('/'):
            self.base_url = '/' + self.base_url
        while self.base_url.endswith('/'):
            self.base_url = self.base_url[:-1]

        # check if all fields in our template have correspondency in params or fillins:
        field_names = set(str_fmt_helper.get_param_names(self.template))
        field_names -= set(self.fill_ins.keys())
        field_names -= {p.name for p in self.params}
        field_names -= {p.name + Param.PARAM_RAW_SUFFIX for p in self.params}

        if field_names:
            raise ValueError('template file has placeholders, which cannot be filled: '
                             +','.join(field_names))

        # log success
        log.debug('template configured; route="%s", %s fill-ins, %s params',
                  self.base_url, len(self.fill_ins), len(self.params))

    def help_text(self) -> str:
        """
        This text can be used as response if filling the template with values fails somehow.
        """
        lines = ['Call this page the following way:',
                 '',
                 f'<trayserver-url>/{self.base_url}/' + '/'.join(p.name for p in self.params),
                 '',
                 'The parameters are as follows:']
        lines += [f'  {p.name}  -  {p.get_help()}' for p in self.params]
        return '\n'.join(lines)

    def read_template(self) -> str:
        fname = os.path.expanduser(self._cfg.get(Section.SITE_TEMPLATE, Key.TPL_FNAME))
        if not os.path.exists(fname):
            raise FileNotFoundError(f'template file not found: {fname}')
        with open(fname, mode='rt', encoding='utf8') as template_file:
            template_data = template_file.read()

        str_fmt_helper.check_fmt_str(template_data)
        return template_data

    def read_fillins(self) -> dict[str, str]:
        if Section.TPL_FILL_INS not in self._cfg:
            return dict()
        return dict(self._cfg[Section.TPL_FILL_INS])

    def read_params(self) -> list[Param]:
        if Section.URL_PARAMS not in self._cfg:
            return []
        return [param_from_argument_str(self._cfg[Section.URL_PARAMS][k])
                for k in sorted(self._cfg[Section.URL_PARAMS].keys())
                ]

    def fill_template(self, param_values:Sequence[str]) -> str:
        if len(param_values) != len(self.params):
            raise ValueError(f'number of parameters ({len(param_values)}'
                             f' not as expected ({len(self.params)})')

        # maps param-name to passed URL parameter
        param_to_urlparm = {p.name:v
                            for (p, v) in zip(self.params, param_values)}

        # build the .format value dictionary
        format_dict = dict()
        format_dict.update(self.fill_ins)
        format_dict.update({k + Param.PARAM_RAW_SUFFIX:v
                            for k, v in param_to_urlparm.items()})
        try:
            format_dict.update({p.name:p.get_value(v)
                                for (p, v) in zip(self.params, param_values)})
        except ValueError as verr:
            raise ValueError('unable to fill template with the values provided') from verr

        # fill values into the template
        try:
            result = self.template.format_map(format_dict)
        except KeyError as kerr:
            raise RuntimeError('not all fields were provided to the template') from kerr

        return result


# pylint: disable=line-too-long
SAMPLE_HTML_CFG_FILE = f"""[{Section.SITE_TEMPLATE}]
; provide the HTML tempate file here
; the template is an HTML file, containing {{name}} placeholders which are later replaced
; by either static text or values from the calling URL (see below)
{Key.TPL_FNAME} = path/to/my.template

; this is the base-URL for this template, it will be available under <trayserver-url>/<base-url>
; it may include sub-paths
{Key.BASE_URL} = my_template/something_else


[{Section.URL_PARAMS}]
; here you specify parameters, which will later be translated and inserted to your template
; these parameters are used in your URL as follows:
; <trayserver-url>/<base-url>/<param 1>/<param 2>/...
; format is:  <number> = <param-name> {Param.PARAM_SEPARATOR} <type> {Param.PARAM_SEPARATOR} <argument> {Param.PARAM_SEPARATOR} <another argument> ...
;  <number> is not evaluated, just used as sort criteria
;  <type> is any of these:  {', '.join(m for m in ParamType)}
;  <argument>s are type specific
; for types {ParamType.REQUIRED}, {ParamType.OPTIONAL_SKIP}, {ParamType.OPTIONAL_ELSE} and {ParamType.OPTIONAL_EMPTY}, the first argument is any string, containing {Param.VALUE_PLACEHOLDER} where the actual parameter value should be passed from the URL; can be static, though.
; for type {ParamType.OPTIONAL_ELSE} the second argument is a static text
; for type {ParamType.ENUM} all arguments are pairs in the form of <param> {Param.ENUM_SEPARATOR} <value>; when <param> is passed via URL, <value> is written into the template; you can specify (max.) 1 static text, which is used as fallback value if an unknown text is passed.
; notes:
; - everything is stripped of whitespace before using it, so feeding spaces or similar requires you to use HTML entities
; - you can insert the names of an {ParamType.ENUM} type parameter (i.e. what is passed via URL, and is on the left side of the "{ParamType.ENUM}") by adding the suffix "{Param.PARAM_RAW_SUFFIX}" (without quotes) to your HTML template

; {ParamType.REQUIRED} takes 1 param, which is directly feed into the template, and must be present
1=param1 | {ParamType.REQUIRED} | %%

; {ParamType.OPTIONAL_SKIP} allows the parameter from the URL to be empty, and completely skips feeding anything to the template in this case
2=param2 | {ParamType.OPTIONAL_SKIP} | my_value=%%

; {ParamType.OPTIONAL_ELSE} uses the second argument (which must be static) if the parameter is passed empty in the URL, otherwise it uses the first argument
3=param3 | {ParamType.OPTIONAL_ELSE} | %% | fallback

; {ParamType.OPTIONAL_EMPTY} feeds the parameter from the URL to the argument, even if it's empty
4=param4 | {ParamType.OPTIONAL_EMPTY} | Something %%

; {ParamType.ENUM} transforms a parameter from the URL into a replacement value, as specified here; you may add one fallback value by adding an argument without "{Param.ENUM_SEPARATOR}"; use {{param5{Param.PARAM_RAW_SUFFIX}}} as a placeholder in your template to insert what's on the left side of the "{Param.ENUM_SEPARATOR}"
5=param5 | {ParamType.ENUM} | prod{Param.ENUM_SEPARATOR}my-production.url | qtst{Param.ENUM_SEPARATOR}my-quality-test.url | devl{Param.ENUM_SEPARATOR}my-dev-test.url


[{Section.TPL_FILL_INS}]
; these placeholders are statically filled with what's specified here
base_domain = https://my.example.org/
"""
