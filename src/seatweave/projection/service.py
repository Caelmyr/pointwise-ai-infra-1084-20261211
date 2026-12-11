"""Produce and explain routing matrices from calibrated worker batches.

The whole ticket is merged by logical contribution before any rounding.  Each
cell may only take the floor or the ceiling of its exact aggregated mass, and
the integer matrix has to satisfy every row service quota and every expert
hard capacity at the same time.  Feasible integer plans are selected with a
lexicographic min-cost flow over the residual (floor -> ceiling) units.
"""

from fractions import Fraction
from math import floor

from ..capture.service import encode_grid, exact_grid
from ..topology.service import coordinates, matrix, quota_delta
from .contracts import DEFAULT_MODE, bounds, compare_scores, margin_limits, objective, quality, validate


def _cell_order(topology):
    return list(coordinates(topology))


def _residual_network(topology, baseline, exact, heat, mode, ordered):
    """Build the residual flow problem for the flexible (non-integer) cells."""
    rows = sorted(topology['rows'])
    experts = sorted(topology['experts'])
    source, sink = 0, len(rows) + len(experts) + 1
    row_node = {row: 1 + index for index, row in enumerate(rows)}
    expert_node = {expert: 1 + len(rows) + index for index, expert in enumerate(experts)}
    edges = []

    def add_edge(tail, head, capacity, cost):
        edges.append({'tail': tail, 'head': head, 'capacity': capacity,
                      'cost': cost, 'flow': 0, 'reverse': len(edges) + 1})
        edges.append({'tail': head, 'head': tail, 'capacity': 0,
                      'cost': tuple(-part for part in cost), 'flow': 0,
                      'reverse': len(edges) - 1})

    zero = (Fraction(0), Fraction(0), 0)
    row_need = {}
    for row in rows:
        need = topology['rows'][row] - sum(baseline[row].values())
        row_need[row] = need
        add_edge(source, row_node[row], need, zero)
    expert_need = {}
    for expert in experts:
        need = topology['experts'][expert] - sum(baseline[row][expert] for row in rows)
        expert_need[expert] = need
        add_edge(expert_node[expert], sink, need, zero)

    flexible = {}
    for index, (row, expert) in enumerate(ordered):
        value = exact[row][expert]
        whole = floor(value)
        if value == whole:
            continue
        fraction = value - whole
        error_delta = Fraction(1) - 2 * fraction
        warm_gain = 1 if heat[row][expert] >= whole + 1 else 0
        # Distinct powers of two make the tertiary weight encode the
        # lexicographically smallest sequence of rounded cells.
        lex_bit = 1 << index
        if mode == 'nearest':
            cost = (error_delta, Fraction(0), lex_bit)
        else:
            cost = (Fraction(-warm_gain), error_delta, lex_bit)
        flexible[(row, expert)] = len(edges)
        add_edge(row_node[row], expert_node[expert], 1, cost)
    return edges, source, sink, row_need, expert_need, flexible


def _shortest_path(edges, node_count, source, sink):
    distance = [None] * node_count
    previous = [None] * node_count
    distance[source] = (Fraction(0), Fraction(0), 0)
    for _ in range(node_count - 1):
        changed = False
        for index, edge in enumerate(edges):
            if edge['capacity'] <= edge['flow'] or distance[edge['tail']] is None:
                continue
            candidate = tuple(a + b for a, b in zip(distance[edge['tail']], edge['cost']))
            current = distance[edge['head']]
            if current is None or candidate < current:
                distance[edge['head']] = candidate
                previous[edge['head']] = index
                changed = True
        if not changed:
            break
    if previous[sink] is None:
        return None
    path = []
    node = sink
    while node != source:
        index = previous[node]
        path.append(index)
        node = edges[index]['tail']
    return path


def integer_plan(source, exact, heat, mode):
    """Round the aggregated exact grid into a feasible integer matrix.

    Returns ``(grid, feasible)``.  When no matrix satisfies the cell bounds and
    both quota axes together, the floor grid is returned with ``feasible``
    false and no card may be issued for it.
    """
    mode = objective(mode)
    topology = source['topology']
    ordered = _cell_order(topology)
    baseline = matrix(topology, int)
    grid = matrix(topology, int)
    for row, expert in ordered:
        lower = floor(exact[row][expert])
        baseline[row][expert] = lower
        grid[row][expert] = lower
    row_need = {row: topology['rows'][row] - sum(baseline[row].values())
                for row in topology['rows']}
    expert_need = {expert: topology['experts'][expert]
                   - sum(baseline[row][expert] for row in topology['rows'])
                   for expert in topology['experts']}
    if any(need < 0 for need in row_need.values()) or any(need < 0 for need in expert_need.values()):
        return grid, False
    wanted = sum(row_need.values())
    if wanted != sum(expert_need.values()) or wanted == 0:
        return grid, wanted == 0
    edges, source_id, sink, _, _, flexible = _residual_network(
        topology, baseline, exact, heat, mode, ordered)
    node_count = 1 + len(topology['rows']) + len(topology['experts']) + 1
    promoted = set()
    for _ in range(wanted):
        path = _shortest_path(edges, node_count, source_id, sink)
        if path is None:
            return grid, False
        for index in path:
            edges[index]['flow'] += 1
            edges[edges[index]['reverse']]['flow'] -= 1
    for (row, expert), edge_index in flexible.items():
        if edges[edge_index]['flow']:
            grid[row][expert] += 1
            promoted.add((row, expert))
    return grid, True


def evaluate(source, heat, mode=DEFAULT_MODE):
    mode = objective(mode)
    topology = source['topology']
    exact = exact_grid(source)
    grid, _ = integer_plan(source, exact, heat, mode)
    return {'capture': source['capture'], 'source': source['source'], 'mode': mode,
            'grid': grid, 'exact': encode_grid(exact),
            'quality': quality(topology, exact, grid, heat),
            'validation': validate(topology, exact, grid)}


def room(source):
    topology = source['topology']
    exact = exact_grid(source)
    baseline = {row: {expert: floor(value) for expert, value in cells.items()}
                for row, cells in exact.items()}
    limits = quota_delta(topology, baseline)
    available = matrix(topology, int)
    ranges = bounds(topology, exact)
    for row, expert in coordinates(topology):
        lo, hi = ranges[row][expert]
        available[row][expert] = hi - lo
    return {'source': source['source'], 'integer_base': baseline,
            'unfilled': {axis: {key: -quantity for key, quantity in values.items()}
                         for axis, values in limits.items()},
            'flexible_cells': available, 'margin_ranges': margin_limits(topology, ranges)}


def difference(first, second):
    if set(first['grid']) != set(second['grid']):
        raise ValueError('cannot compare distinct queue axes')
    changes = []
    for row, cells in first['grid'].items():
        if cells.keys() != second['grid'][row].keys():
            raise ValueError('cannot compare distinct expert axes')
        for expert, value in cells.items():
            later = second['grid'][row][expert]
            if value != later:
                changes.append({'row': row, 'expert': expert, 'from': value, 'to': later})
    return {'same_evidence': first['source'] == second['source'], 'same_grid': not changes,
            'changed_cells': changes, 'costs': compare_scores(first['quality'], second['quality']),
            'prior_valid': first['validation']['safe'],
            'later_valid': second['validation']['safe']}


def explanation(source, result, row, expert):
    exact = exact_grid(source)
    space = bounds(source['topology'], exact)
    ideal = exact[row][expert]
    actual = result['grid'][row][expert]
    return {'source': source['source'], 'row': row, 'expert': expert, 'exact': str(ideal),
            'integer': actual, 'cell_interval': space[row][expert],
            'error': str(abs(actual - ideal))}
