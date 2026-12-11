"""Command line for exact capture, publishing and inference route receipts."""

import argparse
import json
import os
import sqlite3
import sys

from .projection.contracts import DEFAULT_MODE, MODES
from .runtime import demo, read_document, run


OPERANDS = {
    'boot':('file',),'capture':('file',),'evidence':('name',),'room':('name',),
    'contribution':('name','key'),'compare':('name','rack_id'),
    'card':('token',),'card-info':('token',),'wire':('token',),'inspect-wire':('file',),
    'footprint':('token','expert'),'install':('rack_id','token'),
    'route':('rack_id','row','request'),'receipt':('rack_id','request'),
    'fragment-use':('name',),'tally':('name','row','expert'),'slices':('token',),
    'accept-wire':('rack_id','file'),'preview':('rack_id','token'),'device-plan':('rack_id','token'),
    'archive-check':('token','file'),'readiness':('name',),'row-heat':('name','row'),'queue':('name','row'),'audit':('name',),
    'board':('name',),'occupancy':('name','expert'),'export':('name',),'journal':('name',),
}


def arguments():
    parser = argparse.ArgumentParser(prog='seatweave',description='Training capture and live expert seat desk')
    parser.add_argument('--db',default=os.environ.get('SEATWEAVE_DB','seats.sqlite'),help='SQLite journal address')
    commands = parser.add_subparsers(dest='command',required=True)
    for name,fields in OPERANDS.items():
        command = commands.add_parser(name)
        for field in fields:
            command.add_argument(field)
    for name in ('project','publish','cell','quota-issues'):
        cmd = commands.add_parser(name)
        cmd.add_argument('name')
        cmd.add_argument('rack_id')
        if name=='cell':
            cmd.add_argument('row')
            cmd.add_argument('expert')
        cmd.add_argument('--mode',choices=MODES,default=DEFAULT_MODE)
    seat = commands.add_parser('seat')
    seat.add_argument('token')
    seat.add_argument('row')
    seat.add_argument('index',type=int)
    page = commands.add_parser('route-page')
    page.add_argument('name')
    page.add_argument('--after',type=int,default=0)
    page.add_argument('--limit',type=int,default=50)
    for simple in ('catalogue','health','demo'):
        commands.add_parser(simple)
    network = commands.add_parser('serve')
    network.add_argument('--host',default='127.0.0.1')
    network.add_argument('--port',type=int,default=22290)
    bench = commands.add_parser('bench')
    bench.add_argument('--trials',type=int,default=20)
    bench.add_argument('--repeat',type=int,default=64)
    fuzz = commands.add_parser('fuzz')
    fuzz.add_argument('--seed',type=int,default=317)
    fuzz.add_argument('--cases',type=int,default=50)
    return parser


def dispatch(namespace):
    parsed = vars(namespace).copy()
    path = parsed.pop('db')
    name = parsed.pop('command')
    if name=='demo':
        return demo(path)
    if name=='serve':
        from .http import host_service

        return host_service(path,**parsed)
    if name in ('bench','fuzz'):
        from . import diagnostics

        return getattr(diagnostics,name)(**parsed)
    if 'file' in parsed:
        parsed['file'] = read_document(parsed['file'])
    return run(path,name.replace('-','_'),*parsed.values())


def main(argv=None):
    try:
        response = dispatch(arguments().parse_args(argv))
    except (ValueError,LookupError,sqlite3.Error,OSError) as error:
        print(json.dumps({'error':str(error)}),file=sys.stderr)
        return 2
    if response is not None:
        print(json.dumps(response,ensure_ascii=True,sort_keys=True))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
