from unittest import TestCase

from seatweave.rack import contracts, service
from tests.fixtures import NEAR, WARM, boot_doc, commissioning, ticket


class TestRack(TestCase):
    def test_boot_does_not_accept_incomplete_layout(self):
        raw = boot_doc()
        raw['seats']['linen']['south'] = []
        with self.assertRaisesRegex(ValueError,'violates row or expert quotas'):
            contracts.boot(raw)
        raw['seats']['linen']['south'] = [1]
        with self.assertRaisesRegex(ValueError,'warm flags'):
            contracts.boot(raw)

    def test_unmoved_card_advances_epoch_and_retains_warmth(self):
        prior = commissioning()
        plan = ticket(prior)
        following,receipt = service.transition(prior,plan)
        self.assertEqual((prior['epoch'],following['epoch']),(0,1))
        self.assertEqual(receipt['retained_warm'],2)
        self.assertEqual(receipt['moved_seats'],0)
        self.assertEqual(following['seats'],prior['seats'])
        self.assertEqual(following['card'],plan['card'])

    def test_preview_represents_full_swap_without_mutating_heat(self):
        state = commissioning(seats=WARM)
        preview = service.preview(state,ticket(state))
        self.assertEqual(preview['changed_rows'],['copper','linen'])
        self.assertEqual(preview['experts']['north'],
                         {'capacity':1,'kept_warm':0,'cold_after':1,'released':1,'incoming':1})
        self.assertEqual(contracts.grid(state),WARM)
        self.assertEqual(service.row_heat(state,'linen')['experts']['north']['indices'],[0])

    def test_invalid_epoch_and_foreign_target_cannot_mutate_rack(self):
        state = commissioning()
        handle = ticket()
        newer = {**state,'epoch':1,'revision':1,'card':'some-card'}
        with self.assertRaisesRegex(ValueError,'source epoch'):
            service.transition(newer,handle)
        with self.assertRaisesRegex(ValueError,'another rack'):
            service.transition(commissioning('other'),handle)
        self.assertEqual(contracts.grid(newer),NEAR)

    def test_settlement_seats_distinguish_retained_and_fresh_content(self):
        state = commissioning(seats=WARM)
        result = service.new_seats(state,NEAR)
        self.assertEqual(result,{'copper':{'north':[False],'south':[]},'linen':{'north':[],'south':[False]}})
        self.assertEqual(service.warm_effect(state,NEAR)['lost_by_queue'],{'copper':1,'linen':1})
        self.assertEqual(service.occupancy(state,'south')['by_queue'],{'copper':{'seats':1,'warm':1}})

    def test_state_checks_cursor_and_epoch(self):
        okay = commissioning()
        self.assertIs(contracts.checked_state(okay),okay)
        with self.assertRaisesRegex(ValueError,'cursor'):
            contracts.checked_state({**okay,'cursor':{'copper':1,'linen':0}})
        with self.assertRaisesRegex(ValueError,'rack epoch'):
            contracts.checked_state({**okay,'epoch':3,'revision':1})
