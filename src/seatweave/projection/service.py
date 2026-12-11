"""Produce and explain routing matrices from calibrated worker batches."""

from math import floor

from ..capture.service import encode_grid, exact_grid, grouped
from ..topology.service import coordinates, matrix, quota_delta
from .contracts import DEFAULT_MODE, bounds, compare_scores, margin_limits, objective, quality, validate


def batch_round(source, exact, heat, mode):
    grid = matrix(source['topology'],int)
    for fragment in grouped(source).values():
        for (row,expert), mass in fragment.items():
            grid[row][expert] += round(mass)
    return grid


def evaluate(source, heat, mode=DEFAULT_MODE):
    mode = objective(mode)
    topology = source['topology']
    exact = exact_grid(source)
    grid = batch_round(source,exact,heat,mode)
    return {'capture':source['capture'],'source':source['source'],'mode':mode,
            'grid':grid,'exact':encode_grid(exact),
            'quality':quality(topology,exact,grid,heat),
            'validation':validate(topology,exact,grid)}


def room(source):
    topology = source['topology']
    exact = exact_grid(source)
    baseline = {row:{expert:floor(value) for expert,value in cells.items()} for row,cells in exact.items()}
    limits = quota_delta(topology,baseline)
    available = matrix(topology,int)
    ranges = bounds(topology,exact)
    for row,expert in coordinates(topology):
        lo,hi = ranges[row][expert]
        available[row][expert] = hi-lo
    return {'source':source['source'],'integer_base':baseline,
            'unfilled':{axis:{key:-quantity for key,quantity in values.items()} for axis,values in limits.items()},
            'flexible_cells':available,'margin_ranges':margin_limits(topology,ranges)}


def difference(first, second):
    if set(first['grid']) != set(second['grid']):
        raise ValueError('cannot compare distinct queue axes')
    changes = []
    for row,cells in first['grid'].items():
        if cells.keys() != second['grid'][row].keys():
            raise ValueError('cannot compare distinct expert axes')
        for expert,value in cells.items():
            later = second['grid'][row][expert]
            if value != later:
                changes.append({'row':row,'expert':expert,'from':value,'to':later})
    return {'same_evidence':first['source']==second['source'],'same_grid':not changes,
            'changed_cells':changes,'costs':compare_scores(first['quality'],second['quality']),
            'prior_valid':first['validation']['safe'],
            'later_valid':second['validation']['safe']}


def explanation(source, result, row, expert):
    exact = exact_grid(source)
    space = bounds(source['topology'],exact)
    ideal = exact[row][expert]
    actual = result['grid'][row][expert]
    return {'source':source['source'],'row':row,'expert':expert,'exact':str(ideal),'integer':actual,
            'cell_interval':space[row][expert],'error':str(abs(actual-ideal))}
