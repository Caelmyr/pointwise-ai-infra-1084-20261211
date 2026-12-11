"""Verify quantized routing against integral quota and cell contracts."""

from fractions import Fraction
from math import ceil, floor

from ..topology.service import coordinates, integer_grid, quota_delta


MODES = ('nearest','warm')
DEFAULT_MODE = 'nearest'


def objective(value):
    if value not in MODES:
        raise ValueError('mode must be nearest or warm')
    return value


def bounds(topology, exact):
    return {row:{expert:[floor(value),ceil(value)] for expert,value in cells.items()}
            for row,cells in exact.items() if row in topology['rows']}


def validate(topology, exact, target):
    grid = integer_grid(topology,target)
    difference = quota_delta(topology,grid)
    bound = bounds(topology,exact)
    violations = []
    for row,expert in coordinates(topology):
        lo,hi = bound[row][expert]
        value = grid[row][expert]
        if not lo <= value <= hi:
            violations.append({'row':row,'expert':expert,'grid':value,'lower':lo,'upper':hi})
    return {'safe':not violations and not any(value for axis in difference.values() for value in axis.values()),
            'quota_delta':difference,'outside_cells':violations}


def quality(topology, exact, target, heat):
    change = Fraction()
    kept = 0
    losses = {}
    for row,expert in coordinates(topology):
        value = target[row][expert]
        change += abs(value-exact[row][expert])
        available = heat[row][expert]
        preserved = min(value,available)
        kept += preserved
        losses.setdefault(row,0)
        losses[row] += available - preserved
    return {'absolute_error':str(change),'retained_warm':kept,'lost_warm_by_row':losses}


def require(report):
    if not report['validation']['safe']:
        raise ValueError('projection violates integral cell or quota constraints')
    return report


def compare_scores(first,second):
    low_error = Fraction(first['absolute_error'])
    next_error = Fraction(second['absolute_error'])
    retained = first['retained_warm']
    after = second['retained_warm']
    a_better = low_error<=next_error and retained>=after
    b_better = next_error<=low_error and after>=retained
    if a_better and b_better:
        relation = 'equal_costs'
    elif a_better:
        relation = 'first_at_least_as_good'
    elif b_better:
        relation = 'second_at_least_as_good'
    else:
        relation = 'tradeoff'
    return {'relationship':relation,'error_change':str(next_error-low_error),'warm_change':after-retained}


def margin_limits(topology, intervals):
    result = {}
    for axis in ('rows','experts'):
        limits = {key:[0,0] for key in topology[axis]}
        for row,expert in coordinates(topology):
            key = row if axis=='rows' else expert
            low,high = intervals[row][expert]
            limits[key][0] += low
            limits[key][1] += high
        result[axis] = {name:{'range':interval,'quota':topology[axis][name],
                              'within_cell_ranges':interval[0]<=topology[axis][name]<=interval[1]}
                        for name,interval in limits.items()}
    return result


def violations_summary(report):
    checked = report['validation']
    deficits = {}
    excess = {}
    for axis,values in checked['quota_delta'].items():
        deficits[axis] = {key:-value for key,value in values.items() if value<0}
        excess[axis] = {key:value for key,value in values.items() if value>0}
    over = []
    under = []
    for row in checked['outside_cells']:
        target = over if row['grid']>row['upper'] else under
        target.append([row['row'],row['expert']])
    unfilled = {axis:sum(side.values()) for axis,side in deficits.items()}
    wasted = {axis:sum(side.values()) for axis,side in excess.items()}
    return {'source':report['source'],'usable':checked['safe'],'unfilled_seats':unfilled,'excess_seats':wasted,'below_quota':deficits,
            'above_quota':excess,'above_cell_bound':over,'below_cell_bound':under}
