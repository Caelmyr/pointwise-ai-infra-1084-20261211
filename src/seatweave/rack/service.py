"""Install whole routing cards and preserve resident payloads at stable cells."""

from ..media.contracts import MAX_EPOCH, check_destination
from ..topology.contracts import digest
from ..topology.service import coordinates, expert_fill, grid_delta, totals, view
from .contracts import check_cursors, grid, lineage, warm


def temporary_fit(state, target):
    topology = state['topology']
    current = grid(state)
    occupied = totals(topology,current)['experts']
    for row in sorted(topology['rows']):
        for expert,quota in topology['experts'].items():
            needed = max(0,target[row][expert]-current[row][expert])
            if occupied[expert]+needed>quota:
                raise ValueError(f'expert {expert} has no temporary spare seat')
        for expert in topology['experts']:
            occupied[expert] += target[row][expert]-current[row][expert]


def new_seats(state, target):
    topology = state['topology']
    layout = {row:{} for row in topology['rows']}
    for row,expert in coordinates(topology):
        wanted = target[row][expert]
        prior = state['seats'][row][expert]
        if wanted>=len(prior):
            layout[row][expert] = prior+[False]*(wanted-len(prior))
        else:
            keep = min(sum(prior),wanted)
            layout[row][expert] = [True]*keep+[False]*(wanted-keep)
    return layout


def transition(state, card):
    check_destination(card,state['rack'],state['topology'])
    check_cursors(state)
    if state['epoch']!=card['from_epoch']:
        raise ValueError('card source epoch does not match rack')
    if state['epoch']==MAX_EPOCH:
        raise ValueError('rack epoch exhausted')
    topology = state['topology']
    target = card['grid']
    temporary_fit(state,target)
    previous = grid(state)
    layout = new_seats(state,target)
    changes = grid_delta(topology,previous,target)
    changed = changes['changed_rows']
    next_state = {**state,'epoch':state['epoch']+1,'card':card['card'],'seats':layout,
                  'cursor':{row:(0 if row in changed else cursor) for row,cursor in state['cursor'].items()},
                  'revision':state['revision']+1}
    retained = warm_effect(state,target)['retained_total']
    moved = sum(max(0,target[row][expert]-previous[row][expert]) for row,expert in coordinates(topology))
    proof = {'rack':state['rack'],'card':card['card'],'from_epoch':state['epoch'],'epoch':next_state['epoch'],
             'changed_rows':changed,'moved_seats':moved,'retained_warm':retained,
             'expert_load':totals(topology,target)['experts']}
    return next_state,{**proof,'installation':digest('seatweave-installation-v1',proof)}


def board(state):
    topology = state['topology']
    layout = grid(state)
    return {**lineage(state),'grid':layout,'heat':warm(state),'cursor':state['cursor'],
            'occupancy':view(topology,layout),'boot':state['boot']}


def occupancy(state, expert):
    return {'rack':state['rack'],'epoch':state['epoch'],**expert_fill(state['topology'],state['seats'],expert)}


def preview(state,card):
    check_destination(card,state['rack'],state['topology'])
    topology = state['topology']
    target = card['grid']
    changes = grid_delta(topology,grid(state),target)
    before = warm(state)
    per_expert = {}
    for expert in topology['experts']:
        retained = sum(min(target[row][expert],before[row][expert]) for row in topology['rows'])
        per_expert[expert] = {'capacity':topology['experts'][expert],'kept_warm':retained,
                              'cold_after':topology['experts'][expert]-retained,
                              'released':changes['removed']['experts'][expert],
                              'incoming':changes['entered']['experts'][expert]}
    return {'rack':state['rack'],'card':card['card'],'epoch':state['epoch'],
            'changed_rows':changes['changed_rows'],'experts':per_expert,
            'score':sum(item['kept_warm'] for item in per_expert.values())}


def warm_effect(state, target):
    topology = state['topology']
    before = warm(state)
    lost = {row:0 for row in topology['rows']}
    gained = {expert:0 for expert in topology['experts']}
    retained = {}
    for row,expert in coordinates(topology):
        prior = before[row][expert]
        kept = min(prior,target[row][expert])
        lost[row] += prior-kept
        gained[expert] += kept
        retained.setdefault(row,{})[expert] = kept
    return {'rack':state['rack'],'kept':retained,'lost_by_queue':lost,'kept_by_expert':gained,
            'retained_total':sum(gained.values())}


def row_heat(state, row):
    if row not in state['seats']:
        raise LookupError(f'unknown queue {row}')
    data = {}
    for expert,flags in sorted(state['seats'][row].items()):
        data[expert] = {'indices':[offset for offset,hit in enumerate(flags) if hit],
                        'seats':len(flags),'warm':sum(flags),'cold':len(flags)-sum(flags)}
    return {'rack':state['rack'],'row':row,'epoch':state['epoch'],'cursor':state['cursor'][row],
            'experts':data}
