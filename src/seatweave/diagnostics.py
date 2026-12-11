"""Bounded synthetic workload for canonical capture and projection."""

from copy import deepcopy
from fractions import Fraction
from math import ceil
from random import Random
from time import perf_counter
import tracemalloc

from .capture.service import compile_source
from .projection.service import evaluate


def fixture(repeat):
    topology = {'rows':{'copper':1,'linen':1},'experts':{'north':1,'south':1}}
    mass = str(Fraction(1,repeat))
    entries = [{'id':f'{row}-{index}','row':row,'expert':expert,'mass':mass}
               for row,expert in (('copper','north'),('linen','south')) for index in range(repeat)]
    return {'capture':'benchmark','topology':topology,'parts':[{'part':'source','entries':entries}]}


def observation(raw):
    source = compile_source(raw)
    heat = {row:{expert:0 for expert in source['topology']['experts']} for row in source['topology']['rows']}
    return evaluate(source,heat)


def bench(trials=20,repeat=64):
    if type(trials) is not int or not 1<=trials<=200 or type(repeat) is not int or not 1<=repeat<=20_000:
        raise ValueError('invalid benchmark size')
    sample = fixture(repeat)
    elapsed = []
    tracemalloc.start()
    try:
        for _ in range(trials):
            start = perf_counter()
            result = observation(sample)
            elapsed.append(perf_counter()-start)
        _, high = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return {'trials':trials,'rows':repeat*2,'rows_per_second':trials*repeat*2/sum(elapsed),
            'p95_ms':1000*sorted(elapsed)[ceil(trials*.95)-1],'peak_bytes':high,'valid':result['validation']['safe']}


def fuzz(seed=317,cases=50):
    if type(seed) is not int or type(cases) is not int or not 1<=cases<=1000:
        raise ValueError('invalid fuzz size')
    randomizer = Random(seed)
    conflicts = 0
    for _ in range(cases):
        raw = fixture(randomizer.randint(1,40))
        entries = raw['parts'][0]['entries']
        expected = observation(raw)
        altered = deepcopy(raw)
        transformed = altered['parts'][0]['entries']
        transformed.extend(randomizer.sample(entries,randomizer.randint(1,len(entries))))
        transformed.extend([None,None])
        randomizer.shuffle(transformed)
        seen_masses = {Fraction(item['mass']) for item in transformed if item is not None}
        conflicting_mass = next(value for value in (Fraction(1,2),Fraction(1,3),Fraction(2,3),Fraction(3,4))
                                if value not in seen_masses)
        transformed.append({**entries[0],'mass':str(conflicting_mass)})
        # split the equivalent evidence across several non-empty fragments:
        # per-fragment rounding would make the clean replay diverge, while the
        # conflicting tail added below exercises the id-level rejection path
        cut = randomizer.randint(1,max(1,len(transformed)-1))
        clean = deepcopy(transformed[:-1])
        clean_cut = randomizer.randint(1,max(1,len(clean)-1))
        altered['parts'] = [{'part':'head','entries':clean[:clean_cut]},
                            {'part':'tail','entries':clean[clean_cut:]}]
        if observation(altered)!=expected:
            raise AssertionError('logical evidence changed after equivalent packetization')
        altered['parts'] = [{'part':'head','entries':transformed[:cut]},
                            {'part':'tail','entries':transformed[cut:]}]
        try:
            observation(altered)
        except ValueError:
            conflicts += 1
        else:
            raise AssertionError('conflicting source replay was accepted')
    return {'seed':seed,'cases':cases,'conflicts_rejected':conflicts}
