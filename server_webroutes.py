#!/usr/bin/python3
# coding: utf-8
"""
Helper for the Webserver Routes, which generates dir listings, and provides the Url class for
converting between file system and route paths.
Also contains the bottle callbacks for handling web route requests.
"""
import os
import hashlib
import logging
from pathlib import Path
from typing import Callable, Any, BinaryIO, Generator
import xxhash
import bottle

log = logging.getLogger(__name__)


class Url:
    """
    Convenience class for working with URLs and parts of it.
    """

    def __init__(self, *readable_url_parts):
        parts = []
        for readable_url in readable_url_parts:
            if isinstance(readable_url, self.__class__):
                parts += readable_url.parts
            else:
                readable_url = readable_url or ''
                parts += [p for p in readable_url.strip('/').split('/') if p]
        self.__parts = parts

    @property
    def parts(self):
        return self.__parts

    @property
    def abs_url(self):
        return '/' + '/'.join(self.__parts)

    def parent_url(self):
        if len(self.__parts) == 0:
            return None
        return '/' + '/'.join(self.__parts[:-1])

    def join_abs_url(self, *parts):
        more_parts = [p.strip('/') for p in list(parts)]
        return '/' + '/'.join(self.__parts + more_parts)

    def to_path(self, base_path):
        return os.path.join(base_path, *self.parts)

    def __str__(self):
        return '(' + self.__class__.__name__ + ')[' + self.abs_url + ']'


DIR_PAGE_TEMPLATE = """<!DOCTYPE html>
<html>
    <head>
        <style>
            ul {{ padding: 0; list-style: none}}
            li {{ list-style: none;
                  padding: 0 .1em .1em .7em;
                  margin: 0; }}
            a:link {{ color: #808080;
                      text-decoration: none; }}
            a:visited {{ color: #808080;
                         text-decoration: none; }}
            a:hover {{ color: #ff7d12; }}
            a:active {{ color: #ff7d12; }}
            .odd {{ background-color: white; }}
            .even {{ background-color: #f8f8f8; }}
        </style>
    </head>
    <body>
        <h1>{basedir}</h1>
        <ul>
{dirlisting}
        </ul>
    </body>
</html>"""

DIR_LIST_TEMPLATE = """        <li class="{{css_class}}">
          <a href="{web_path}">{icon}&nbsp;{fname}</a>
        </li>"""
ICO_FILE = '&#x1F4C3;'
ICO_DIR = '&#128193;'


def get_dirlisting(base_dir:str, base_route:str, url:Url) -> str:
    current_dir = url.to_path(base_dir)
    if base_route.endswith('/'):
        base_route = base_route[:-1]
    lines = []

    def make_line(fname, web_path, icon):
        return DIR_LIST_TEMPLATE.format(web_path=web_path, icon=icon, fname=fname)

    parent_url = url.parent_url()
    if parent_url:
        lines.append(make_line(fname='..', web_path=base_route + parent_url, icon=ICO_DIR))

    for fname in sorted(
            os.listdir(current_dir),
            key=lambda p: (not os.path.isdir(os.path.join(current_dir, p)), p.casefold())):
        is_dir = os.path.isdir(os.path.join(current_dir, fname))  # base_dir, *url.parts
        lines.append(make_line(fname=fname,
                               web_path=base_route + url.join_abs_url(fname),
                               icon=ICO_DIR if is_dir else ICO_FILE))

    html_lines = '\n'.join([l.format(css_class='even' if n % 2 == 0 else 'odd')
                            for n, l in enumerate(lines)])

    return DIR_PAGE_TEMPLATE.format(basedir=url.abs_url, dirlisting=html_lines)


MAX_SIZE_FOR_HASHING = 50 * 2 ** 20  # 50 MiB
HASH_READ_BLOCK_SIZE = 256 * 2 ** 10  # 256 kiB


def read_blockwise(f:BinaryIO, block_size:int) -> Generator[bytes]:
    if block_size <= 0:
        raise ValueError('block size must be >0')
    while True:
        data = f.read(block_size)
        yield data
        if len(data) == 0:
            break


def calc_etag(fname:str) -> str:
    """
    Calculates the Entity Tag for a given file.
    Raises FileNotFoundError if the file does not exist, otherwise this function uses the
    file size, file name and, if it can be quickly calculated, the file CRC, to generate the
    tag.

    For CRC calculation we use xxh3 (which is quite fast, even faster than zlib.adler32), in
    combination with block-wise reading of data (in tests that only cost 2/3 of just file.read()).
    On my system a 750MiB file was read in just above 0.5 seconds, but to be safe we won't calculate
    the hash for files too big.

    In case no hashing was done, the file modification time is used instead. This should give
    enough uniqueness to the ETag, at least for our home use.
    """
    if not os.path.exists(fname):
        raise FileNotFoundError(f'not found: "{fname}"')

    stats = os.stat(fname)
    file_hash:Any = ''
    if stats.st_size > MAX_SIZE_FOR_HASHING:
        file_hash = stats.st_mtime

    else:
        with open(fname, mode='rb') as the_file:
            hasher = xxhash.xxh3_64()
            for block in read_blockwise(the_file, HASH_READ_BLOCK_SIZE):
                hasher.update(block)
            file_hash = hasher.hexdigest()

    etag_raw = f'{file_hash}:{stats.st_size}:{fname}'
    return hashlib.sha1(bytes(etag_raw, encoding='utf8')).hexdigest()


def is_subdir_of(path:str, parent_path:str) -> bool:
    """
    Checks if a path is a sub-directory to another (parent-)dir, or if it's equal.
    """
    p_path = Path(path)
    p_base = Path(parent_path)
    return p_base in p_path.parents or p_path == p_base


def make_get_callback(base_path:str, base_route:str) -> Callable:
    """
    Callback will try to resolve the denominated path (relative to the base_path)
    and, if it's a directory, it will (a) call index.html or (b) list the dir content.
    If it was a file, it'll return the static file with a custom ETag.
    """

    def cb(whereto=''):
        url = Url(whereto)
        full_url = Url(base_route, url)
        target_path = os.path.normpath(url.to_path(base_path))

        if not is_subdir_of(target_path, base_path):
            # if the base path is not part of the target path, the target points elsewhere
            # which may be an error, or some creative use of the routing. We only allow
            # serving files within the target path
            raise bottle.HTTPError(status='403 Forbidden')

        if not os.path.exists(target_path):
            return bottle.HTTPResponse(body='not found:\n' + target_path,
                                       status=404)

        if os.path.isdir(target_path):
            if os.path.exists(os.path.join(target_path, 'index.html')):
                redirect_to = full_url.join_abs_url('/index.html')
                bottle.redirect(redirect_to)  # will abort execution here
            return get_dirlisting(base_dir=base_path, base_route=base_route, url=url)

        return bottle.static_file(url.abs_url,
                                  root=base_path,
                                  etag=calc_etag(target_path),
                                  headers={'Cache-Control':'no-cache,no-store'})

    return cb


def make_put_callback(base_path:str) -> Callable:
    """
    WebDav PUT callback, which will compare the sent ETag (is sent in the If-Match header,
    and, if it matches, we may continue saving), and store the file (which is sent via
    the request body) to where the URL points.
    Sents the updated ETag back.
    """

    def cb(whereto=''):
        url = Url(whereto)
        target_path = os.path.normpath(url.to_path(base_path))

        if not is_subdir_of(target_path, base_path):
            # if the base path is not part of the target path, the target points elsewhere
            # which may be an error, or some creative use of the routing. We only allow
            # serving files within the target path
            raise bottle.HTTPError(status='403 Forbidden')

        log.debug('writing PUT data to: "%s"', target_path)
        if_match_hdr = bottle.request.headers.get('If-Match', None)

        if (not if_match_hdr or if_match_hdr == '*'):
            log.warning('received If-Match=*, file will be overwritten')

        elif (expected_etag := calc_etag(target_path)) != if_match_hdr:
            log.debug('received etag ("%s") did not match expected ETag ("%s")',
                      if_match_hdr, expected_etag)
            raise bottle.HTTPError(
                status='412 Precondition failed: ETag not matching',
                body=('the ETag sent in the If-Match header does not match the ETag that'
                      ' was sent to you earlier. Most likely the file was changed on the'
                      ' server in the meantime.'))

        with open(target_path, mode='wb') as out_file:
            out_file.write(bottle.request.body.read())  # @UndefinedVariable

        return bottle.HTTPResponse(status='204 No Content',
                                   headers={'ETag': calc_etag(target_path)})

    return cb


def make_options_callback() -> Callable:
    """
    The OPTIONS call is simply returning a dummy set of functions in its Allow-Header,
    and sends some bogus data into the 'dav'-header, since TiddlyWiki only checks if
    the header is present, not if it's actually containing valid data.
    """

    def cb(_=''):
        return bottle.HTTPResponse(status='200 OK',
                                   headers={'Allow': 'GET,HEAD,OPTIONS,PUT',
                                            'dav': 'DummyDav for TiddlyWiki'})

    return cb
