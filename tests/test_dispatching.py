from unittest import TestCase

from seatweave.dispatching import contracts, service
from seatweave.rack import contracts as machine
from tests.fixtures import TOPOLOGY, boot_doc, commissioning


class TestDispatching(TestCase):
    def test_real_cold_route_warms_the_selected_resident(self):
        raw = boot_doc()
        raw['seats']['copper']['north'][0] = False
        state = machine.boot(raw)
        updated,first = service.serve(state,'copper','cold')
        self.assertFalse(first['route']['cache_hit'])
        self.assertFalse(state['seats']['copper']['north'][0])
        _,second = service.serve(updated,'copper','warm')
        self.assertTrue(second['route']['cache_hit'])
        self.assertEqual(second['route']['revision'],2)

    def test_request_replay_is_bound_to_rack_and_queue(self):
        _,served = service.serve(commissioning(),'copper','x')
        receipt = served['route']
        self.assertEqual(contracts.replay(receipt,'bench','copper','x'),{'repeated':True,'route':receipt})
        with self.assertRaisesRegex(ValueError,'different queue'):
            contracts.replay(receipt,'bench','linen','x')
        with self.assertRaisesRegex(ValueError,'another rack'):
            contracts.check(receipt,'other')

    def test_export_uses_receipt_order_and_actual_outcomes(self):
        state,first = service.serve(commissioning(),'copper','x')
        _,second = service.serve(state,'linen','y')
        receipts = [first['route'],second['route']]
        report = service.export('bench',receipts)
        self.assertEqual(report['warm'],2)
        self.assertEqual(report['by_expert'],{'north':1,'south':1})
        self.assertIn('x,copper,north,0,True',report['csv'])
        with self.assertRaisesRegex(ValueError,'revision order'):
            service.export('bench',list(reversed(receipts)))

    def test_queue_ranges_and_readiness_preserve_seat_order(self):
        state = commissioning()
        queue = service.queue_view(state,'copper')
        self.assertEqual((queue['next_expert'],queue['next_hit']),('north',True))
        self.assertEqual(queue['ranges'][0]['warm_slots'],[0])
        self.assertEqual(service.empty_queues(state)['warm_seats'],2)
        with self.assertRaisesRegex(LookupError,'unknown queue'):
            service.destination(state,'unrouted')

    def test_audit_follows_boot_and_finds_claim_outside_portfolio(self):
        state,first = service.serve(commissioning(),'copper','valid')
        normal = service.route_audit(state,[first['route']],[],{})
        self.assertTrue(normal['matches'])
        mismatched = contracts.make(commissioning(),'copper','south',0,'other',True)
        flagged = service.route_audit(state,[mismatched],[],{})
        self.assertEqual(flagged['outside_seat'],['other'])
        self.assertFalse(flagged['matches'])

    def test_queue_metrics_and_pagination_validate_boundaries(self):
        _,first = service.serve(commissioning(),'copper','x')
        report = service.queue_metrics([first['route']],TOPOLOGY)
        self.assertEqual(report['copper']['warm'],1)
        self.assertEqual(report['linen']['requests'],0)
        self.assertEqual(service.page_arguments(4,2),(4,2))
        with self.assertRaisesRegex(ValueError,'receipt page'):
            service.page_arguments(-1,2)
