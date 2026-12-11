"""Resolve actual route slots and retain one immutable result per request."""

from collections import Counter
from copy import deepcopy
import csv
from io import StringIO

from ..rack.contracts import check_cursors
from ..topology.contracts import digest, identifier
from ..topology.service import locate
from .contracts import check, make


CSV_KEYS = ('request','row','expert','seat','cache_hit','epoch','card','revision','receipt')


def destination(state,row):
    identifier(row,'queue')
    check_cursors(state)
    if row not in state['cursor']:
        raise LookupError(f'unknown queue {row}')
    expert,slot = locate(state['topology'],state['seats'],row,state['cursor'][row])
    return expert,slot,state['seats'][row][expert][slot]


def serve(state,row,request):
    identifier(request,'request')
    expert,offset,hit = destination(state,row)
    document = make(state,row,expert,offset,request,hit)
    changed = deepcopy(state)
    changed['seats'][row][expert][offset] = True
    changed['cursor'][row] = (changed['cursor'][row]+1)%state['topology']['rows'][row]
    changed['revision'] += 1
    return changed,{'repeated':False,'route':document}


def route_metrics(receipts):
    by_epoch = {}
    by_expert = Counter()
    cold = warm = 0
    for row in receipts:
        epoch = str(row['epoch'])
        subset = by_epoch.setdefault(epoch,{'warm':0,'cold':0})
        subset['warm' if row['cache_hit'] else 'cold'] += 1
        by_expert[row['expert']] += 1
        warm += int(row['cache_hit'])
        cold += int(not row['cache_hit'])
    return {'requests':warm+cold,'warm':warm,'cold':cold,'by_epoch':by_epoch,'by_expert':dict(by_expert)}


def export(rack, rows):
    metrics = route_metrics(rows)
    text = StringIO(newline='')
    writer = csv.DictWriter(text,fieldnames=CSV_KEYS,extrasaction='ignore',lineterminator='\n')
    writer.writeheader()
    previous = 0
    for row in rows:
        check(row,rack)
        if row['revision']<=previous:
            raise ValueError('route journal is out of revision order')
        previous = row['revision']
        writer.writerow(row)
    return {'rack':rack,**metrics,'routes':rows,'csv':text.getvalue(),
            'export':digest('seatweave-route-export-v1',{'rack':rack,'routes':rows})}


def page_arguments(after,limit):
    if type(after) is not int or after<0 or type(limit) is not int or not 1<=limit<=200:
        raise ValueError('invalid route receipt page')
    return after,limit


def queue_view(state,row):
    chosen,offset,hit = destination(state,row)
    options = []
    cursor = 0
    for expert,flags in sorted(state['seats'][row].items()):
        if flags:
            options.append({'expert':expert,'from_offset':cursor,'until_offset':cursor+len(flags),
                            'warm_slots':[index for index,flag in enumerate(flags) if flag]})
            cursor += len(flags)
    return {'rack':state['rack'],'row':row,'epoch':state['epoch'],'next_expert':chosen,
            'next_seat':offset,'next_hit':hit,'ranges':options}


def route_audit(state,receipts,installs,tickets):
    rack = state['rack']
    expected = {0:(None,state['boot_grid'])}
    for row in installs:
        card = tickets[row['card']]
        expected[row['epoch']] = (card['card'],card['grid'])
    defaults = {'unknown_epoch':[],'changed_card':[],'outside_seat':[]}
    previous = 0
    for receipt in receipts:
        check(receipt,rack)
        revision = receipt['revision']
        if revision<=previous or revision>state['revision']:
            raise ValueError('route revision outside ledger history')
        previous = revision
        if receipt['epoch'] not in expected:
            defaults['unknown_epoch'].append(receipt['request'])
            continue
        token,grid = expected[receipt['epoch']]
        if receipt['card']!=token:
            defaults['changed_card'].append(receipt['request'])
            continue
        amount = grid.get(receipt['row'],{}).get(receipt['expert'],0)
        if not 0<=receipt['seat']<amount:
            defaults['outside_seat'].append(receipt['request'])
    return {'rack':rack,'checked':len(receipts),'matches':not any(defaults.values()),**defaults}


def queue_metrics(rows, topology):
    result = {}
    for row, seats in topology['rows'].items():
        result[row] = {'quota':seats,'requests':0,'warm':0,'cold':0,'experts':{}}
    for receipt in rows:
        bucket = result.get(receipt['row'])
        if bucket is None:
            raise ValueError('receipt row is missing in topology')
        bucket['requests'] += 1
        bucket['warm' if receipt['cache_hit'] else 'cold'] += 1
        per_expert = bucket['experts']
        name = receipt['expert']
        per_expert[name] = per_expert.get(name,0)+1
    return result


def empty_queues(state):
    quotas = state['topology']['rows']
    visible = [row for row,value in sorted(quotas.items()) if value]
    unavailable = [row for row,value in sorted(quotas.items()) if not value]
    ready_seats = sum(quotas[row] for row in visible)
    warm_seats = sum(sum(flags) for row in visible for flags in state['seats'][row].values())
    return {'rack':state['rack'],'epoch':state['epoch'],'ready':visible,'empty':unavailable,
            'seats':ready_seats,'warm_seats':warm_seats}
