#!python3
# coding: utf-8
"""
Creates a Todo list from data in Trello and/or Redmine.

Also caches data, so you won't bug the other side too often.
"""
import os
import json
import logging
from datetime import datetime, timedelta
from typing import Optional, Any
import requests
from PySide6 import QtCore as Qc

log = logging.getLogger(__name__)


class TrelloListWatcher:

    def __init__(self, api_key:str, api_token:str, interval_min:int, board_name:str, list_name:str):
        """
        Parameters:
            api_key: Trello API key
            api_token: Trello API OAuth token
            interval_min: refresh interval in minutes
        """
        self.api_key:str = api_key
        self.api_token:str = api_token
        self.interval:int = interval_min
        self.board_name:str = board_name
        self.list_name:str = list_name

        if not self.api_key or not self.api_token:
            raise ValueError('Trello API key and/or token are missing')

        if not self.board_name or not self.list_name:
            raise ValueError('Board and/or List name are missing')

        if not self.interval:
            raise ValueError('Readout interval is missing')

        self.last_update:Optional[datetime] = None
        self.current_data:list[str] = []
        self.list_id:Optional[int] = None

    def _query(self, path:str, params:Optional[dict]=None):
        url = 'https://api.trello.com/1/' + path
        headers = {"Accept": "application/json"}
        query = {'key': self.api_key,
                 'token': self.api_token}
        query.update(params or {})
        response = requests.request('GET', url, headers=headers, params=query, timeout=120)
        if not response.ok:
            raise RuntimeError(f'Call failed ({response.status_code}): {response.text}')
        return response.text

    def _find_list(self) -> None:
        """
        curl --request GET ^
             --url "https://api.trello.com/1/members/me/boards/?filter=open&lists=open&key=<key>&token=<token>" ^
             --header "Accept: application/json"
        """
        board_name = self.board_name
        list_name = self.list_name

        board_search = json.loads(self._query('members/me/boards',
                                              {'filter': 'open', 'lists': 'open'}))

        list_id = None
        for b in board_search:
            if b['name'] != board_name:
                continue
            for l in b['lists']:
                if l['name'] != list_name:
                    continue
                list_id = l['id']
                break
            if list_id:
                break

        self.list_id = list_id

    def _extract_labels(self, json_data:Any) -> list[tuple[str, str]]:
        result = []
        try:
            for label in json_data['labels']:
                result.append((label['name'], label['color']))

        except Exception as ex:
            log.warning('trouble getting labels: %s', ex)

        return result

    def _retrieve_cards(self, link_classes:list[str]) -> None:
        """
        curl --request GET ^
             --url "https://api.trello.com/1/lists/<list-id>/cards/?key=<key>&token=<token>" ^
             --header "Accept: application/json"
        """
        if not self.list_id:
            self._find_list()
            if not self.list_id:
                raise RuntimeError('Missing list ID')

        cards_list = json.loads(self._query('/lists/' + str(self.list_id) + '/cards'))

        cards = [(c['pos'], c['name'], c['url'], self._extract_labels(c)) for c in cards_list]
        data = []
        if link_classes:
            classes = 'class="' + ' '.join(link_classes) + '" '
        else:
            classes = ''

        for card in sorted(cards):
            labels = ''
            if card[3]:
                for lbl in card[3]:
                    labels += f'<span style="border:0.4em solid {lbl[1]}; padding:0.2em 0.4em; font-size:60%">{lbl[0]}</span>'
                labels += ' '

            html_card = f'<a {classes}href="{card[2]}" target="_blank">{labels}{card[1]}</a>'
            data.append(html_card)

        self.current_data = data
        self.last_update = datetime.now()

    def get_tasks(self, link_classes:list[str]) -> list[str]:
        if (not self.interval
            or (not self.last_update
                or (datetime.now() - self.last_update) > timedelta(minutes=self.interval))):
            log.debug('retrieving cards')
            self._retrieve_cards(link_classes)
        return self.current_data


class RedmineMyTickets:

    def __init__(self, api_key:str, base_url:str, interval_min:int):
        self.api_key:str = api_key
        self.base_url:str = base_url
        self.interval:int = interval_min

        if not self.api_key or not self.base_url:
            raise ValueError('Redmine API key and/or base URL are missing')

        if not self.interval:
            raise ValueError('Readout interval is missing')

        if not self.base_url.endswith('/'):
            self.base_url += '/'

        self.current_data:list[str] = []
        self.last_update:Optional[datetime] = None

    def _query_open_tickets(self) -> str:
        """
        curl -v -X GET^
             -H "Content-Type: application/json" ^
             -H "X-Redmine-API-Key:<api-key>" ^
             "<base-url>/issues.json?status_id=open&assigned_to_id=me"
        """
        if not self.base_url:
            raise RuntimeError('base_url is missing!')

        url = self.base_url + 'issues.json'
        headers = {'Accept': 'application/json',
                   'X-Redmine-API-Key': self.api_key}
        params = {'status_id': 'open',
                  'assigned_to_id': 'me'}

        response = requests.request('GET', url, headers=headers, params=params, timeout=120)

        if not response.ok:
            raise RuntimeError(f'Call failed ({response.status_code}): {response.text}')
        return response.text

    def get_issue_link(self, issue_no:int) -> str:
        if not self.base_url:
            raise RuntimeError('base_url is missing!')
        return self.base_url + '/issues/' + str(issue_no)

    def _retrieve_my_open_tickets(self, link_classes:list[str]) -> None:
        ticket_data = json.loads(self._query_open_tickets())
        data = []

        if link_classes:
            classes = 'class="' + ' '.join(link_classes) + '" '
        else:
            classes = ''

        if 'issues' in ticket_data:
            for ticket in ticket_data['issues']:
                ticket_id = ticket['id']
                ticket_title = ticket['subject']
                html_data = (f'<a {classes}href="'
                             +self.get_issue_link(ticket_id)
                             +'" target="_blank">'
                             +f'#{ticket_id}</a>&nbsp;{ticket_title}')
                data.append(html_data)

        self.current_data = data
        self.last_update = datetime.now()

    def get_tickets(self, link_classes:list[str]) -> list[str]:
        if (not self.interval
            or (not self.last_update
                or (datetime.now() - self.last_update) > timedelta(minutes=self.interval))):
            log.debug('retrieving ticket data')
            self._retrieve_my_open_tickets(link_classes)
        return self.current_data


DEFAULT_TEMPLATE = """<!DOCTYPE html><html lang="de">
<head><meta name="viewport" content="width=device-width,initial-scale=1.0"/><title>Todo</title></head>
<body><ul>{list_items}</ul></body></html>"""


class TodoList(Qc.QObject):
    trello:Optional[TrelloListWatcher] = None
    redmine:Optional[RedmineMyTickets] = None

    def __init__(self, todo_template_fname:Optional[str], line_format:Optional[str],
                 link_classes:list[str], parent=None):
        super().__init__(parent)
        if todo_template_fname and os.path.exists(todo_template_fname):
            todo_template_fname = os.path.normpath(todo_template_fname)
            log.debug('loading todo template from %s', todo_template_fname)
            with open(todo_template_fname, mode='rt', encoding='utf8') as template_file:
                self.todo_template = template_file.read()

        else:
            if todo_template_fname and not os.path.exists(todo_template_fname):
                log.warning('todo template file not found: %s', todo_template_fname)

            log.debug('using default/fallback todo template')
            self.todo_template = DEFAULT_TEMPLATE

        self.line_format = line_format or '{line}'
        self.link_classes = link_classes

    def set_up_trello_watcher(self, api_key:str, api_token:str, board_name:str, list_name:str,
                              interval_min:int):
        self.trello = TrelloListWatcher(api_key=api_key, api_token=api_token,
                                        interval_min=interval_min,
                                        board_name=board_name, list_name=list_name)
        log.debug('initialized trello watcher')

    def set_up_redmine_watcher(self, api_key:str, base_url:str, interval_min:int):
        self.redmine = RedmineMyTickets(api_key=api_key, base_url=base_url,
                                        interval_min=interval_min)
        log.debug('initialized redmine watcher')

    def get_items_html(self):
        try:
            items = []
            if self.trello:
                trello_tasks = [self.line_format.format(line=task)
                                for task in self.trello.get_tasks(self.link_classes)]
                items += trello_tasks
            if self.redmine:
                redmine_tickets = [self.line_format.format(line=ticket)
                                   for ticket in self.redmine.get_tickets(self.link_classes)]
                items += redmine_tickets

            template = self.todo_template
            return template.format(list_items='\n'.join(items))

        except KeyError as kerr:
            log.exception(kerr)
            return 'error filling the todo template'

        except Exception as ex:
            log.exception(ex)
            return 'error getting todo list'
