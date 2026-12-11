"""Read exact nonnegative contributions and validate worker fragment fields."""

from fractions import Fraction
import re

from ..topology.contracts import MAX_SEAT, coordinate, identifier, shape, specification


NUMBER = re.compile(r'[+]?(?:[0-9]+(?:\.[0-9]+)?|[0-9]+/[0-9]+)\Z')
MAX_PARTS = 1024
MAX_ROWS = 60_000


def exact(value):
    if type(value) is int and 0 <= value <= MAX_SEAT:
        return Fraction(value)
    if not isinstance(value,str) or len(value)>40 or NUMBER.fullmatch(value) is None:
        raise ValueError('mass must be a nonnegative integer, decimal or fraction string')
    try:
        number = Fraction(value)
    except (ValueError,ZeroDivisionError) as error:
        raise ValueError('invalid exact mass') from error
    if number > MAX_SEAT:
        raise ValueError('mass exceeds rack scale')
    return number


def entry(topology, raw):
    item = shape(raw,('id','row','expert','mass'),'contribution')
    row,expert = coordinate(topology,item['row'],item['expert'])
    return {'id':identifier(item['id'],'contribution id'),'row':row,'expert':expert,
            'mass':str(exact(item['mass']))}


def read(raw):
    value = shape(raw,('capture','topology','parts'),'capture')
    topology = specification(value['topology'])
    sources = value['parts']
    if not isinstance(sources,list) or len(sources)>MAX_PARTS:
        raise ValueError('invalid fragment list')
    total = 0
    parts = {}
    for item in sources:
        part = shape(item,('part','entries'),'fragment')
        label = identifier(part['part'],'fragment id')
        rows = part['entries']
        if not isinstance(rows,list):
            raise ValueError('fragment entries must be a list')
        total += len(rows)
        if total>MAX_ROWS:
            raise ValueError('too many contribution rows')
        normalized = [None if row is None else entry(topology,row) for row in rows]
        if label in parts and parts[label]!=normalized:
            raise ValueError('fragment label reused for a different packet')
        parts[label] = normalized
    return {'capture':identifier(value['capture'],'capture'),
            'topology':topology,'parts':dict(sorted(parts.items()))}
