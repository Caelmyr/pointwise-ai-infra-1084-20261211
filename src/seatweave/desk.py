"""Operator workflows shared by the command line and local HTTP service."""

from .capture import service as capture
from .dispatching import service as routing
from .dispatching.contracts import replay, check as check_route
from .media import service as media
from .media.contracts import inspect
from .projection import service as projection
from .projection.contracts import DEFAULT_MODE, violations_summary
from .rack import service as rack
from .rack.contracts import boot, checked_state, warm
from .topology.contracts import coordinate, identifier


class Desk:
    def __init__(self, store):
        self.store = store

    def source(self,name):
        item = self.store.capture(identifier(name,'capture'))
        if item is None:
            raise LookupError(f'unknown capture {name}')
        return capture.check_source(item)

    def state(self,name):
        item = self.store.rack(identifier(name,'rack'))
        if item is None:
            raise LookupError(f'unknown rack {name}')
        return checked_state(item)

    def boot(self,raw):
        state = boot(raw)
        label = state['rack']
        with self.store.writer():
            prior = self.store.rack(label)
            if prior:
                if state['boot']!=prior['boot']:
                    raise ValueError('rack already commissioned with a different layout')
                return {'repeated':True,'rack':rack.board(prior)}
            self.store.boot(state)
            return {'repeated':False,'rack':rack.board(state)}

    def capture(self,raw):
        item = capture.compile_source(raw)
        with self.store.writer():
            prior = self.store.capture(item['capture'])
            if prior is not None and prior['source']!=item['source']:
                raise ValueError('capture label already holds other logical evidence')
            if prior is None:
                self.store.save_capture(item)
        return {'repeated':prior is not None,'source':capture.describe(prior or item)}

    def evidence(self,name):
        return capture.describe(self.source(name))

    def contribution(self,name,key):
        return capture.trace(self.source(name),key)

    def fragment_use(self,name):
        return capture.fragment_use(self.source(name))

    def tally(self,name,row,expert):
        return capture.tally(self.source(name),row,expert)

    def room(self,name):
        return projection.room(self.source(name))

    def context(self, name, rack_id):
        source = self.source(name)
        target = self.state(rack_id)
        if source['topology']!=target['topology']:
            raise ValueError('capture quotas differ from rack topology')
        return source,target

    def project(self,name,rack_id,mode=DEFAULT_MODE):
        source,target = self.context(name,rack_id)
        return projection.evaluate(source,warm(target),mode)

    def quota_issues(self,name,rack_id,mode=DEFAULT_MODE):
        return violations_summary(self.project(name,rack_id,mode))

    def compare(self,name,rack_id):
        first = self.project(name,rack_id,'nearest')
        second = self.project(name,rack_id,'warm')
        return {'nearest':first,'warm':second,'changes':projection.difference(first,second)}

    def cell(self,name,rack_id,row,expert,mode=DEFAULT_MODE):
        source,target = self.context(name,rack_id)
        coordinate(source['topology'],row,expert)
        result = projection.evaluate(source,warm(target),mode)
        return projection.explanation(source,result,row,expert)

    def publish(self,name,rack_id,mode=DEFAULT_MODE):
        with self.store.writer():
            source,target = self.context(name,rack_id)
            outcome = projection.evaluate(source,warm(target),mode)
            card = media.issue(outcome,target)
            prior = self.store.card(card['card'])
            if prior is None:
                self.store.save_card(card)
            return {'repeated':prior is not None,'card':card,'quality':outcome['quality']}

    def card(self,token):
        found = self.store.card(identifier(token,'card'))
        if found is None:
            raise LookupError(f'unknown routing card {token}')
        return inspect(found)

    def accept_wire(self,rack_id,envelope):
        with self.store.writer():
            target = self.state(rack_id)
            candidate = media.unwire(envelope)
            result = media.accept(envelope,self.source(candidate['capture']),target)
            duplicate = self.store.card(candidate['card']) is not None
            if not duplicate:
                self.store.save_card(candidate)
            return {**result,'repeated':duplicate}

    def seat(self,token,row,index):
        return media.seat(self.card(token),row,index)

    def slices(self,token):
        return media.slices(self.card(token))

    def preview(self,rack_id,token):
        return rack.preview(self.state(rack_id),self.card(token))

    def device_plan(self,rack_id,token):
        return media.change_preview(self.card(token),self.state(rack_id))

    def archive_check(self,token,raw):
        return media.verify_retained(self.card(token),media.unwire(raw))

    def card_info(self,token):
        return media.describe(self.card(token))

    def wire(self,token):
        return media.wire(self.card(token))

    def footprint(self,token,expert):
        return media.footprint(self.card(token),expert)

    def install(self,rack_id,token):
        with self.store.writer():
            current = self.state(rack_id)
            card = self.card(token)
            existing = self.store.event(rack_id,'install',token)
            if existing is not None:
                return {'repeated':True,'active':current['card']==token,'installation':existing}
            next_state,receipt = rack.transition(current,card)
            self.store.commit_event(next_state,'install',token,receipt)
            return {'repeated':False,'active':True,'installation':receipt}

    def inspect_wire(self,raw):
        return media.describe(media.unwire(raw))

    def route(self,rack_id,row,request):
        identifier(request,'request')
        with self.store.writer():
            current = self.state(rack_id)
            prior = self.store.event(rack_id,'route',request)
            if prior is not None:
                return replay(prior,rack_id,row,request)
            next_state,result = routing.serve(current,row,request)
            self.store.commit_event(next_state,'route',request,result['route'])
            return result

    def receipt(self,rack_id,request):
        self.state(rack_id)
        prior = self.store.event(rack_id,'route',identifier(request,'request'))
        if prior is None:
            raise LookupError(f'unknown request {request}')
        return check_route(prior,rack_id)

    def board(self,name):
        return rack.board(self.state(name))

    def occupancy(self,name,expert):
        return rack.occupancy(self.state(name),expert)

    def queue(self,name,row):
        return routing.queue_view(self.state(name),row)

    def route_page(self,name,after=0,limit=50):
        self.state(name)
        routing.page_arguments(after,limit)
        return self.store.slice(name,'route',after,limit)

    def audit(self,name):
        with self.store.reader():
            state = self.state(name)
            installs = self.store.history(name,'install')
            cards = {item['card']:self.card(item['card']) for item in installs}
            routes = self.store.history(name,'route')
            return {'journal':self.store.continuity(name),'routes':routing.route_audit(state,routes,installs,cards)}

    def export(self,name):
        state = self.state(name)
        history = self.store.history(name,'route')
        return {**routing.export(name,history),'queues':routing.queue_metrics(history,state['topology'])}

    def readiness(self,name):
        return routing.empty_queues(self.state(name))

    def row_heat(self,name,row):
        return rack.row_heat(self.state(name),row)

    def journal(self,name):
        self.state(name)
        return {'rack':name,'checkpoints':self.store.checkpoints(name),
                'installations':self.store.history(name,'install')}

    def catalogue(self):
        return self.store.catalogue()

    def health(self):
        return self.store.health()
