#!python3
# coding: utf-8
"""
Some string.format helper to deal with advanced configuration.
"""
import string
from typing import Optional, Iterable, Mapping, Any


def get_param_names(formatted_str:str) -> Iterable[str]:
    """
    For a string with {..} placeholders, return all parameter names.
    """
    field_names = {v[1]
                   for v in string.Formatter().parse(formatted_str)
                   if v[1] is not None}
    return field_names


def insert_values(formatted_str:str, values:Optional[Mapping[str, Any]]):
    """
    Insert values into placeholders (i.e. format the string).
    Raises ValueErrors if something is wrong.
    """
    required_fields = get_param_names(formatted_str)
    if not required_fields:
        return formatted_str

    if not values:
        raise ValueError('values must not be empty/None')

    missing_values = {f for f in required_fields if f not in values}
    if missing_values:
        raise ValueError('Missing data for the following placeholders: '
                         +','.join(missing_values))

    try:
        return formatted_str.format(**values)

    except KeyError as ex:
        # add some details for debugging, as KeyErrors should not happen at this point
        raise KeyError(f'could not format "{formatted_str}", values="{values}"') from ex


def check_fmt_str(formatted_str:str):
    """
    Check a formatted string for (some) consistency:
        - is the formatter able to identify all placeholders
        - are there multiline field names
        - are there field names with leading/trailing white space

    Raises ValueError if any check fails.
    """
    try:
        parse_data = string.Formatter().parse(formatted_str)
        field_names = {v[1] for v in parse_data if v[1] is not None}

    except ValueError as ex:
        raise ValueError('HTTP template error, '
                         'please check all placeholders and correct escaping of { / }') from ex

    for f in field_names:
        if '\n' in f:
            raise ValueError('field name contains new-line, '
                             f'check correct escaping of {{ / }}: "{f}"')
        if f != f.strip():
            raise ValueError('field name contains leading or trailing whitespace, '
                             f'check correct escaping of {{ / }}: "{f}"')
