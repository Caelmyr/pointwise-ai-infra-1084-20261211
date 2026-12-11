"""Routing receipt format and cross-generation readback checks."""

from ..topology.contracts import MAX_SEAT, digest, identifier, integer, shape


FIELDS = {'receipt','rack','request','row','expert','seat','cache_hit','epoch','card','revision'}


def make(state,row,expert,offset,key,warm):
    data = {'rack':state['rack'],'request':key,'row':row,'expert':expert,
            'seat':offset,'cache_hit':warm,'epoch':state['epoch'],'card':state['card'],
            'revision':state['revision']+1}
    return {**data,'receipt':digest('seatweave-route-v1',data)}


def check(receipt,rack):
    shape(receipt,FIELDS,'route receipt')
    if receipt['rack']!=rack:
        raise ValueError('receipt refers to another rack')
    for name in ('rack','request','row','expert','receipt'):
        identifier(receipt[name],name)
    if receipt['card'] is not None:
        identifier(receipt['card'],'card')
    integer(receipt['seat'],0,MAX_SEAT-1,'seat offset')
    integer(receipt['epoch'],0,2**31-1,'route epoch')
    if type(receipt['revision']) is not int or receipt['revision']<=0 or type(receipt['cache_hit']) is not bool:
        raise ValueError('invalid route receipt counters')
    body = {name:receipt[name] for name in FIELDS-{'receipt'}}
    if digest('seatweave-route-v1',body)!=receipt['receipt']:
        raise ValueError('route receipt checksum mismatch')
    return receipt


def replay(receipt,rack,row,request):
    check(receipt,rack)
    if receipt['row']!=row or receipt['request']!=request:
        raise ValueError('request id already served a different queue')
    return {'repeated':True,'route':receipt}
