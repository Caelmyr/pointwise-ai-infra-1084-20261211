from copy import deepcopy

from seatweave.capture.service import compile_source
from seatweave.media.service import issue
from seatweave.projection.service import evaluate
from seatweave.rack.contracts import boot, warm


TOPOLOGY = {'rows':{'copper':1,'linen':1},'experts':{'north':1,'south':1}}
NEAR = {'copper':{'north':1,'south':0},'linen':{'north':0,'south':1}}
WARM = {'copper':{'north':0,'south':1},'linen':{'north':1,'south':0}}


def boot_doc(rack='bench',seats=NEAR):
    return {'rack':rack,'topology':deepcopy(TOPOLOGY),
            'seats':{row:{expert:[True]*amount for expert,amount in cells.items()} for row,cells in seats.items()}}


def contribution(key,row,expert,mass):
    return {'id':key,'row':row,'expert':expert,'mass':mass}


def capture_doc(name='integer',parts=None):
    if parts is None:
        parts = {'one':[contribution('a','copper','north',1),contribution('b','linen','south','1.0')]}
    return {'capture':name,'topology':deepcopy(TOPOLOGY),
            'parts':[{'part':part,'entries':rows} for part,rows in parts.items()]}


def commissioning(name='bench',seats=NEAR):
    return boot(boot_doc(name,seats))


def ticket(state=None,document=None):
    state = state if state is not None else commissioning()
    source = compile_source(document if document is not None else capture_doc())
    result = evaluate(source,warm(state))
    return issue(result,state)
