"""Shared identity, capacity and cell vocabulary for the inference rack."""

from hashlib import sha256
import json
import re


TOKEN = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}\Z')
MAX_AXIS = 16
MAX_SEAT = 512


def identifier(value, field):
    if not isinstance(value,str) or TOKEN.fullmatch(value) is None:
        raise ValueError(f'invalid {field}')
    return value


def shape(value, keys, field):
    if not isinstance(value,dict) or set(value) != set(keys):
        raise ValueError(f'invalid {field} fields')
    return value


def integer(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'invalid {field}')
    return value


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',',':'))


def digest(domain, value):
    return sha256((domain+'\n'+encoded(value)).encode('ascii')).hexdigest()


def axis(document, name):
    if not isinstance(document,dict) or not 1 <= len(document) <= MAX_AXIS:
        raise ValueError(f'{name} axis must contain 1 to {MAX_AXIS} labels')
    result = {}
    for key, quantity in document.items():
        tag = identifier(key, name)
        result[tag] = integer(quantity,0,MAX_SEAT,'seat quota')
    return dict(sorted(result.items()))


def specification(raw):
    raw = shape(raw,('rows','experts'),'topology')
    rows = axis(raw['rows'],'row')
    experts = axis(raw['experts'],'expert')
    total = sum(rows.values())
    if total == 0 or sum(experts.values()) != total:
        raise ValueError('row and expert quotas must agree and be nonzero')
    if total > MAX_SEAT:
        raise ValueError('topology exceeds the rack seat limit')
    return {'rows':rows,'experts':experts}


def coordinate(topology,row,expert):
    if identifier(row,'queue') not in topology['rows']:
        raise ValueError(f'unknown queue {row}')
    if identifier(expert,'expert') not in topology['experts']:
        raise ValueError(f'unknown expert {expert}')
    return row,expert
