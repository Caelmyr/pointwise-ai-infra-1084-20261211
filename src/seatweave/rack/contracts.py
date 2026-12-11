"""Validate seat residency and define rack identities."""

from ..topology.contracts import MAX_SEAT, digest, identifier, integer, shape, specification
from ..topology.service import checked_cells, fingerprint, permits


def seat_list(value):
    if not isinstance(value,list) or len(value)>MAX_SEAT or any(type(flag) is not bool for flag in value):
        raise ValueError('seats must be an array of warm flags')
    return value.copy()


def count(topology, seats, measure):
    return checked_cells(topology,seats,lambda flags:measure(seat_list(flags)))


def grid(state):
    return count(state['topology'],state['seats'],len)


def warm(state):
    return count(state['topology'],state['seats'],sum)


def boot(raw):
    value = shape(raw,('rack','topology','seats'),'rack boot')
    rack = identifier(value['rack'],'rack')
    topology = specification(value['topology'])
    seats = checked_cells(topology,value['seats'],seat_list)
    state = {'rack':rack,'topology':topology,'seats':seats,'epoch':0,'card':None,
             'cursor':{row:0 for row in topology['rows']},'revision':0}
    state['boot_grid'] = permits(topology,grid(state))
    state['boot'] = digest('seatweave-rack-boot-v1',value)
    return state


def lineage(state):
    return {'rack':state['rack'],'epoch':state['epoch'],'card':state['card'],
            'profile':fingerprint(state['topology']),'revision':state['revision']}


def check_cursors(state):
    if set(state['cursor']) != set(state['topology']['rows']):
        raise ValueError('rack cursors disagree with queue topology')
    for row,cursor in state['cursor'].items():
        total = state['topology']['rows'][row]
        integer(cursor,0,max(total-1,0),'queue cursor')
    return state


def checked_state(state):
    topology = specification(state['topology'])
    permits(topology,grid(state))
    identifier(state['rack'],'rack')
    if type(state['revision']) is not int or state['revision']<0:
        raise ValueError('rack revision must be nonnegative')
    integer(state['epoch'],0,min(2**31-1,state['revision']),'rack epoch')
    if state['card'] is not None:
        identifier(state['card'],'card identity')
    elif state['epoch']!=0:
        raise ValueError('installed rack epoch does not have a card')
    return check_cursors(state)
