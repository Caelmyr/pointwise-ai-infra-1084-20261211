from unittest import TestCase

from seatweave.topology import contracts, service
from tests.fixtures import NEAR, TOPOLOGY, WARM, boot_doc


class TestTopology(TestCase):
    def test_capacity_requires_equal_nonzero_margins(self):
        for raw in ({'rows':{'a':0},'experts':{'b':0}},
                    {'rows':{'a':2},'experts':{'b':1}},
                    {'rows':{'a':True},'experts':{'b':1}}):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                contracts.specification(raw)
        self.assertEqual(contracts.specification(TOPOLOGY),TOPOLOGY)

    def test_coordinate_and_matrix_axes_are_exact(self):
        with self.assertRaisesRegex(ValueError,'unknown expert'):
            contracts.coordinate(TOPOLOGY,'copper','west')
        with self.assertRaisesRegex(ValueError,'matrix row labels'):
            service.integer_grid(TOPOLOGY,{'copper':NEAR['copper']})
        with self.assertRaisesRegex(ValueError,'matrix expert labels'):
            service.integer_grid(TOPOLOGY,{**NEAR,'linen':{'south':1}})

    def test_each_margin_is_checked_independently(self):
        wrong = {'copper':{'north':1,'south':0},'linen':{'north':1,'south':0}}
        self.assertEqual(service.quota_delta(TOPOLOGY,wrong),
                         {'rows':{'copper':0,'linen':0},'experts':{'north':1,'south':-1}})
        with self.assertRaisesRegex(ValueError,'violates row or expert quotas'):
            service.permits(TOPOLOGY,wrong)
        self.assertEqual(service.permits(TOPOLOGY,WARM),WARM)

    def test_live_exchange_deltas_keep_entered_and_released_separate(self):
        change = service.grid_delta(TOPOLOGY,WARM,NEAR)
        self.assertEqual(change['changed_rows'],['copper','linen'])
        self.assertEqual(change['entered']['experts'],{'north':1,'south':1})
        self.assertEqual(change['removed']['experts'],{'north':1,'south':1})
        self.assertEqual(change['changes']['copper'],{'north':1,'south':-1})

    def test_route_ranges_and_columns_use_the_same_coordinates(self):
        indexes = service.queue_ranges(TOPOLOGY,WARM,'copper')
        self.assertEqual(indexes,[{'expert':'south','from_seat':0,'until_seat':1}])
        self.assertEqual(service.locate(TOPOLOGY,boot_doc(seats=WARM)['seats'],'copper',0),('south',0))
        self.assertEqual(service.cell_view(TOPOLOGY,WARM,'copper','south')['expert_quota'],1)

    def test_expert_fill_counts_actual_warm_seats(self):
        actual = boot_doc(seats=WARM)['seats']
        actual['linen']['north'][0] = False
        answer = service.expert_fill(TOPOLOGY,actual,'north')
        self.assertEqual(answer['allocated'],1)
        self.assertEqual(answer['by_queue'],{'linen':{'seats':1,'warm':0}})
        self.assertEqual(answer['cold'],1)
        self.assertEqual(service.view(TOPOLOGY,WARM)['seats'],2)
