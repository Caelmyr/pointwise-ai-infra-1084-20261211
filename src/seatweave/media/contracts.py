"""Content-addressed routing plan documents and verification."""

from ..projection.contracts import objective
from ..topology.contracts import digest, identifier, integer, shape, specification
from ..topology.service import fingerprint, permits


SCHEMA = 1
CARD_FIELDS = {'card','schema','source','capture','objective','rack','topology','profile','from_epoch','grid'}
MAX_EPOCH = 2**31-1


def sign(document):
    return digest('seatweave-card-v1',document)


def inspect(document):
    shape(document,CARD_FIELDS,'routing card')
    if type(document['schema']) is not int or document['schema'] != SCHEMA:
        raise ValueError('unsupported card schema')
    for field in ('source','capture','rack','profile','card'):
        identifier(document[field],field)
    objective(document['objective'])
    integer(document['from_epoch'],0,MAX_EPOCH,'source epoch')
    topology = specification(document['topology'])
    permits(topology,document['grid'])
    if fingerprint(topology)!=document['profile']:
        raise ValueError('card topology fingerprint mismatch')
    body = {key:value for key,value in document.items() if key!='card'}
    if sign(body)!=document['card']:
        raise ValueError('routing card checksum mismatch')
    return document


def check_destination(document, rack, topology):
    inspect(document)
    if document['rack']!=rack:
        raise ValueError('card addresses another rack')
    if document['profile']!=fingerprint(topology):
        raise ValueError('card targets another rack topology')
    return document


def read_identity(document):
    inspect(document)
    return {name:document[name] for name in ('card','capture','rack','source','objective','from_epoch','profile')}


def verify_evidence(document, source):
    from ..capture.service import exact_grid
    from ..projection.contracts import validate

    inspect(document)
    if document['source']!=source['source'] or document['capture']!=source['capture']:
        raise ValueError('card names different capture evidence')
    if document['topology']!=source['topology']:
        raise ValueError('card quotas differ from capture quotas')
    validation = validate(source['topology'],exact_grid(source),document['grid'])
    if not validation['safe']:
        raise ValueError('card does not satisfy its capture cell bounds')
    return validation


def destination_status(card,current):
    check_destination(card,current['rack'],current['topology'])
    installed = current['card']==card['card']
    from_epoch = card['from_epoch']
    live_epoch = current['epoch']
    if installed:
        state = 'active'
    elif from_epoch==live_epoch:
        state = 'eligible'
    elif from_epoch<live_epoch:
        state = 'stale'
    else:
        state = 'future'
    return {'card':card['card'],'rack':current['rack'],'epoch':live_epoch,'source_epoch':from_epoch,'state':state}
