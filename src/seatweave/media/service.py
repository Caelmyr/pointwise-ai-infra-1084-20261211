"""Publish checked plans and render the portable device document."""

import json

from ..projection.contracts import require
from ..topology.contracts import encoded, shape
from ..topology.service import fingerprint, queue_ranges, totals
from .contracts import SCHEMA, inspect, read_identity, sign


FORMAT = 'seatweave-card/1'


def issue(report, snapshot):
    require(report)
    body = {'schema':SCHEMA,'source':report['source'],'capture':report['capture'],
            'objective':report['mode'],'rack':snapshot['rack'],'topology':snapshot['topology'],
            'profile':fingerprint(snapshot['topology']),'from_epoch':snapshot['epoch'],'grid':report['grid']}
    return inspect({**body,'card':sign(body)})


def wire(card):
    inspect(card)
    return {'format':FORMAT,'document':encoded(card),'card':card['card']}


def unwire(envelope):
    shape(envelope,('format','document','card'),'routing envelope')
    if envelope['format'] != FORMAT or not isinstance(envelope['document'],str):
        raise ValueError('unrecognized routing envelope')
    try:
        card = json.loads(envelope['document'])
    except (ValueError,TypeError) as error:
        raise ValueError('invalid routing envelope JSON') from error
    inspect(card)
    if envelope != wire(card):
        raise ValueError('routing envelope is not canonical')
    return card


def describe(card):
    record = read_identity(card)
    topology = card['topology']
    routing = totals(topology,card['grid'])
    return {**record,'schema':card['schema'],'rows':routing['rows'],'experts':routing['experts'],
            'seats':sum(routing['rows'].values())}


def footprint(card, expert):
    inspect(card)
    if expert not in card['topology']['experts']:
        raise LookupError(f'unknown expert {expert}')
    distribution = {row:experts[expert] for row,experts in card['grid'].items() if experts[expert]}
    return {'card':card['card'],'expert':expert,'seat_quota':card['topology']['experts'][expert],
            'seat_total':sum(distribution.values()),'by_queue':distribution}


def accept(envelope, source, state):
    from .contracts import destination_status, verify_evidence

    card = unwire(envelope)
    verification = verify_evidence(card,source)
    destination = destination_status(card,state)
    if destination['state'] not in ('eligible','active'):
        raise ValueError('portable card does not name the active source epoch')
    return {'card':card,'verification':verification,'destination':destination}


def slices(card):
    inspect(card)
    topology = card['topology']
    rows = [{'row':row,'total':quota,'intervals':queue_ranges(topology,card['grid'],row)}
            for row,quota in sorted(topology['rows'].items())]
    return {'card':card['card'],'rack':card['rack'],'rows':rows}


def change_preview(card, current):
    from .contracts import destination_status
    from ..topology.service import grid_delta

    status = destination_status(card,current)
    prior = {row:{expert:len(flags) for expert,flags in cells.items()} for row,cells in current['seats'].items()}
    impact = grid_delta(card['topology'],prior,card['grid'])
    return {**status,'plan':describe(card),'changed_rows':impact['changed_rows'],
            'leaving_by_expert':impact['removed']['experts'],'entering_by_expert':impact['entered']['experts']}


def verify_retained(card,saved):
    inspect(card)
    inspect(saved)
    if card['card']!=saved['card']:
        raise ValueError('archive refers to a different card')
    if wire(card)!=wire(saved):
        raise ValueError('archive body has changed')
    return {'card':card['card'],'preserved':True,'schema':card['schema']}


def seat(card,row,offset):
    from ..topology.contracts import integer

    inspect(card)
    topology = card['topology']
    if row not in topology['rows']:
        raise LookupError(f'unknown queue {row}')
    total = topology['rows'][row]
    if total == 0:
        raise ValueError('queue has no assigned slots')
    seat_index = integer(offset,0,total-1,'seat index')
    ranges = queue_ranges(topology,card['grid'],row)
    binding = next(item for item in ranges if seat_index < item['until_seat'])
    return {'card':card['card'],'row':row,'seat':seat_index,'expert':binding['expert'],
            'expert_cell_seat':seat_index-binding['from_seat']}
