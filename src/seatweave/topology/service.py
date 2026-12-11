"""Create and inspect dense matrices in the rack's canonical coordinates."""

from .contracts import MAX_SEAT, coordinate, digest, integer


def coordinates(topology):
    return ((row,expert) for row in sorted(topology['rows']) for expert in sorted(topology['experts']))


def matrix(topology, fill):
    return {row:{expert:fill() for expert in sorted(topology['experts'])}
            for row in sorted(topology['rows'])}


def checked_cells(topology, raw, read):
    if not isinstance(raw,dict) or set(raw) != set(topology['rows']):
        raise ValueError('matrix row labels differ from topology')
    result = {}
    for row, cells in sorted(raw.items()):
        if not isinstance(cells,dict) or set(cells) != set(topology['experts']):
            raise ValueError(f'matrix expert labels differ in queue {row}')
        result[row] = {expert:read(value) for expert,value in sorted(cells.items())}
    return result


def integer_grid(topology, raw):
    return checked_cells(topology,raw,lambda value:integer(value,0,MAX_SEAT,'integer cell'))


def totals(topology, seats):
    rows = {key:0 for key in topology['rows']}
    experts = {key:0 for key in topology['experts']}
    for row,expert in coordinates(topology):
        quantity = seats[row][expert]
        rows[row] += quantity
        experts[expert] += quantity
    return {'rows':rows,'experts':experts}


def quota_delta(topology, values):
    measured = totals(topology,values)
    return {axis:{key:measured[axis][key]-target for key,target in topology[axis].items()}
            for axis in ('rows','experts')}


def permits(topology, grid):
    valid = integer_grid(topology,grid)
    issue = quota_delta(topology,valid)
    if any(value for axis in issue.values() for value in axis.values()):
        raise ValueError('grid violates row or expert quotas')
    return valid


def fingerprint(topology):
    return digest('seatweave-topology-v1',topology)


def view(topology, grid):
    valid = integer_grid(topology,grid)
    result = totals(topology,valid)
    return {'topology':fingerprint(topology),'seats':sum(result['rows'].values()),
            'margins':result,'quota_delta':quota_delta(topology,valid),
            'nonempty_cells':sum(bool(valid[row][expert]) for row,expert in coordinates(topology))}


def cell_view(topology, grid, row, expert):
    coordinate(topology,row,expert)
    values = totals(topology,grid)
    return {'row':row,'expert':expert,'seats':grid[row][expert],
            'row_total':values['rows'][row],'row_quota':topology['rows'][row],
            'expert_total':values['experts'][expert],'expert_quota':topology['experts'][expert]}


def locate(topology, seats, row, offset):
    if row not in topology['rows']:
        raise LookupError(f'unknown queue {row}')
    size = topology['rows'][row]
    if size == 0:
        raise ValueError('queue has no allocated seats')
    slot = integer(offset,0,size-1,'routing offset')
    for expert in sorted(topology['experts']):
        assigned = len(seats[row][expert])
        if slot < assigned:
            return expert,slot
        slot -= assigned
    raise ValueError('routing offset exceeds actual seat capacity')


def grid_delta(topology, before, after):
    prior = integer_grid(topology,before)
    later = integer_grid(topology,after)
    changes = matrix(topology,int)
    entered = matrix(topology,int)
    left = matrix(topology,int)
    for row,expert in coordinates(topology):
        delta = later[row][expert]-prior[row][expert]
        changes[row][expert] = delta
        entered[row][expert] = max(0,delta)
        left[row][expert] = max(0,-delta)
    return {'changes':changes,'entered':totals(topology,entered),'removed':totals(topology,left),
            'changed_rows':[row for row,cells in changes.items() if any(cells.values())]}


def expert_fill(topology, layout, expert):
    if expert not in topology['experts']:
        raise LookupError(f'unknown expert {expert}')
    row_sizes = {}
    for row in sorted(topology['rows']):
        flags = layout[row][expert]
        if flags:
            row_sizes[row] = {'seats':len(flags),'warm':sum(flags)}
    allocated = sum(item['seats'] for item in row_sizes.values())
    warm = sum(item['warm'] for item in row_sizes.values())
    return {'expert':expert,'quota':topology['experts'][expert],'allocated':allocated,
            'warm':warm,'cold':allocated-warm,'queues':list(row_sizes),'by_queue':row_sizes}


def queue_ranges(topology, grid, row):
    if row not in topology['rows']:
        raise LookupError(f'unknown queue {row}')
    bounds = []
    offset = 0
    for expert in sorted(topology['experts']):
        amount = integer(grid[row][expert],0,MAX_SEAT,'expert seat share')
        if amount:
            bounds.append({'expert':expert,'from_seat':offset,'until_seat':offset+amount})
            offset += amount
    if offset != topology['rows'][row]:
        raise ValueError('queue ranges do not fill the configured row')
    return bounds
