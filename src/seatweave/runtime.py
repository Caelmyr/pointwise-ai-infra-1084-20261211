"""Load caller inputs and run the desk from a local process."""

from pathlib import Path
import json

from .desk import Desk
from .journal.service import Store


MAX_INPUT = 16*1024*1024


def pairs(rows):
    data = {}
    for key,value in rows:
        if key in data:
            raise ValueError(f'duplicate JSON key {key}')
        data[key] = value
    return data


def invalid_constant(value):
    raise ValueError(f'unsupported JSON constant {value}')


def decode(data):
    if len(data)>MAX_INPUT:
        raise ValueError('input is too large')
    return json.loads(data,object_pairs_hook=pairs,parse_constant=invalid_constant)


def read_document(path):
    with Path(path).open('rb') as stream:
        return decode(stream.read(MAX_INPUT+1))


def run(path, operation, *values):
    with Store.open(path) as store:
        return getattr(Desk(store),operation)(*values)


def demo(path):
    with Store.open(path) as store:
        desk = Desk(store)
        catalogue = desk.catalogue()
        existing = {rack['rack'] for rack in catalogue['racks']} | {row['capture'] for row in catalogue['captures']}
        suffix = 1
        while f'demo-{suffix}' in existing:
            suffix += 1
        name = f'demo-{suffix}'
        topology = {'rows':{'copper':1,'linen':1},'experts':{'north':1,'south':1}}
        seats = {'copper':{'north':[True],'south':[]},'linen':{'north':[],'south':[False]}}
        desk.boot({'rack':name,'topology':topology,'seats':seats})
        entries = [{'id':'a','row':'copper','expert':'north','mass':1},
                   {'id':'b','row':'linen','expert':'south','mass':1}]
        desk.capture({'capture':name,'topology':topology,'parts':[{'part':'full','entries':entries}]})
        published = desk.publish(name,name)
        installed = desk.install(name,published['card']['card'])
        served = [desk.route(name,row,'query-'+row)['route'] for row in topology['rows']]
        return {'rack':name,'card':published,'installation':installed,'routes':served,'export':desk.export(name)}
