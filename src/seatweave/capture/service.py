"""Build one evidence identity from logical contributions, preserving packet provenance."""

from fractions import Fraction

from ..topology.contracts import coordinate, digest
from ..topology.service import coordinates, matrix, quota_delta
from .contracts import read


def compile_source(raw):
    normalized = read(raw)
    logical = {}
    first_part = {}
    locations = {}
    padding = 0
    repeats = 0
    for part,entries in normalized['parts'].items():
        for row in entries:
            if row is None:
                padding += 1
                continue
            key = row['id']
            if key in logical:
                if logical[key]!=row:
                    raise ValueError(f'conflicting contribution {key}')
                repeats += 1
            else:
                first_part[key] = part
                logical[key] = row
            locations.setdefault(key,set()).add(part)
    ordered = [logical[key] for key in sorted(logical)]
    identity = {'capture':normalized['capture'],'topology':normalized['topology'],'entries':ordered}
    return {**identity,'source':digest('seatweave-capture-v1',identity),
            'owners':first_part,'locations':{key:sorted(parts) for key,parts in locations.items()},
            'transport':{'fragments':len(normalized['parts']),'padding':padding,'repeats':repeats}}


def exact_grid(source):
    totals = matrix(source['topology'],Fraction)
    for row in source['entries']:
        totals[row['row']][row['expert']] += Fraction(row['mass'])
    return totals


def grouped(source):
    result = {}
    for entry in source['entries']:
        placement = source['owners'][entry['id']]
        bucket = result.setdefault(placement,{})
        cell = entry['row'],entry['expert']
        bucket[cell] = bucket.get(cell,Fraction()) + Fraction(entry['mass'])
    return result


def encode_grid(grid):
    return {row:{col:str(value) for col,value in cells.items()} for row,cells in grid.items()}


def describe(source):
    grid = exact_grid(source)
    topology = source['topology']
    return {'capture':source['capture'],'source':source['source'],'transport':source['transport'],
            'entries':len(source['entries']),'exact':encode_grid(grid),
            'quota_delta':encode_grid(quota_delta(topology,grid)),
            'positive_cells':sum(grid[row][col]>0 for row,col in coordinates(topology))}


def trace(source, key):
    entry = next((row for row in source['entries'] if row['id']==key),None)
    if entry is None:
        raise LookupError(f'unknown contribution {key}')
    return {'source':source['source'],'entry':entry,'fragments':source['locations'][key],
            'first_fragment':source['owners'][key]}


def check_source(source):
    names = [record['id'] for record in source['entries']]
    if names != sorted(set(names)):
        raise ValueError('logical source entries must have unique ordered identities')
    if set(names)!=source['owners'].keys() or set(names)!=source['locations'].keys():
        raise ValueError('logical source lacks transport provenance')
    for key in names:
        carriers = source['locations'][key]
        if not carriers or carriers!=sorted(set(carriers)) or source['owners'][key]!=carriers[0]:
            raise ValueError(f'invalid fragment provenance for {key}')
    identity = {name:source[name] for name in ('capture','topology','entries')}
    if digest('seatweave-capture-v1',identity)!=source['source']:
        raise ValueError('logical capture digest mismatch')
    return source


def fragment_use(source):
    check_source(source)
    counts = {}
    for key,fragments in source['locations'].items():
        for part in fragments:
            item = counts.setdefault(part,{'unique_received':0,'adopted':0,'duplicates':0})
            item['unique_received'] += 1
            if part==source['owners'][key]:
                item['adopted'] += 1
            else:
                item['duplicates'] += 1
    return {'source':source['source'],'contributing_fragments':dict(sorted(counts.items())),
            'recorded_fragments':source['transport']['fragments'],
            'padding_rows':source['transport']['padding']}


def tally(source,row,expert):
    coordinate(source['topology'],row,expert)
    exact = Fraction()
    adopted = []
    for entry in source['entries']:
        if entry['row']==row and entry['expert']==expert:
            exact += Fraction(entry['mass'])
            adopted.append(entry['id'])
    return {'row':row,'expert':expert,'source':source['source'],
            'mass':str(exact),'contributions':adopted}
