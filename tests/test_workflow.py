"""End-to-end regression tests for the capture-to-routing workflow.

These tests pin the two repaired contracts:

* a whole ticket is merged by logical contribution id before any rounding, so
  slicing, repacking and re-sending the same evidence cannot change the
  integer card;
* a fully occupied rack settles a feasible swap atomically, without any
  temporary spare seat, while every invalid attempt leaves state and journal
  untouched.
"""

import json
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from seatweave.capture.service import compile_source
from seatweave.desk import Desk
from seatweave.journal.service import Store
from seatweave.media.contracts import sign
from seatweave.media.service import issue
from seatweave.projection import service as projection
from seatweave.projection.contracts import require
from seatweave.rack import service as rack
from seatweave.rack.contracts import boot, grid, warm
from seatweave.runtime import read_document


SAMPLES = Path(__file__).resolve().parent.parent / 'samples'
NEAREST_GRID = {'copper': {'north': 1, 'south': 0}, 'linen': {'north': 0, 'south': 1}}
WARM_GRID = {'copper': {'north': 0, 'south': 1}, 'linen': {'north': 1, 'south': 0}}


def sample(name):
    return read_document(SAMPLES / f'{name}.json')


def bench():
    return boot(sample('rack'))


class TestWholeTicketReduction(TestCase):
    def setUp(self):
        self.heat = warm(bench())
        self.sources = {name: compile_source(sample(name))
                        for name in ('whole', 'split', 'repacked')}

    def test_packetization_does_not_change_evidence_or_integer_grid(self):
        digests = {name: source['source'] for name, source in self.sources.items()}
        self.assertEqual(len(set(digests.values())), 1)
        for mode in ('nearest', 'warm'):
            cards = {}
            for name, source in self.sources.items():
                report = projection.evaluate(source, self.heat, mode)
                self.assertTrue(report['validation']['safe'])
                cards[name] = report['grid']
            self.assertEqual(len({json.dumps(value, sort_keys=True) for value in cards.values()}), 1,
                             'integer card must be stable under slices and resends')

    def test_nearest_minimizes_total_absolute_error(self):
        report = projection.evaluate(self.sources['whole'], self.heat, 'nearest')
        self.assertEqual(report['grid'], NEAREST_GRID)
        self.assertEqual(report['quality']['absolute_error'], '2/5')
        self.assertEqual(report['quality']['retained_warm'], 0)

    def test_warm_maximizes_hot_seats_before_absolute_error(self):
        report = projection.evaluate(self.sources['whole'], self.heat, 'warm')
        self.assertEqual(report['grid'], WARM_GRID)
        self.assertEqual(report['quality']['retained_warm'], 2)
        self.assertEqual(report['quality']['absolute_error'], '18/5')

    def test_decimal_and_fraction_notation_merge_to_one_exact_grid(self):
        grid = projection.exact_grid(self.sources['repacked'])
        self.assertEqual(grid['copper']['north'], Fraction(9, 10))
        self.assertEqual(grid['copper']['south'], Fraction(1, 10))
        self.assertEqual(grid['linen']['north'], Fraction(1, 10))
        self.assertEqual(grid['linen']['south'], Fraction(9, 10))
        self.assertEqual(self.sources['repacked']['transport'],
                         {'fragments': 4, 'padding': 2, 'repeats': 1})

    def test_transport_chunks_are_not_the_logical_identity(self):
        # same fragment label and ordering, different logical content must
        # produce a different source digest rather than inheriting any identity
        original = sample('whole')
        rebranded = sample('whole')
        rebranded['capture'] = 'other-ticket'
        rebranded['parts'][0]['entries'][0] = {
            **rebranded['parts'][0]['entries'][0], 'mass': '3/5'}
        self.assertNotEqual(compile_source(rebranded)['source'],
                            compile_source(original)['source'])
        # identical logical content carried by a single chunk keeps identity
        merged = sample('split')
        merged['parts'] = [{'part': 'brand-new-chunk',
                            'entries': [entry for part in merged['parts']
                                        for entry in part['entries']]}]
        self.assertEqual(compile_source(merged)['source'],
                         compile_source(original)['source'])

    def test_identical_objective_ties_use_sorted_cell_lexicographic_order(self):
        topology = {'rows': {'copper': 1, 'linen': 1}, 'experts': {'north': 1, 'south': 1}}
        from fractions import Fraction
        exact = {row: {expert: Fraction(1, 2) for expert in topology['experts']}
                 for row in topology['rows']}
        cold = {row: {expert: 0 for expert in topology['experts']} for row in topology['rows']}
        plan, feasible = projection.integer_plan({'topology': topology}, exact, cold, 'nearest')
        self.assertTrue(feasible)
        self.assertEqual(plan, WARM_GRID)

    def test_infeasible_ticket_cannot_be_issued(self):
        source = compile_source(sample('impossible'))
        report = projection.evaluate(source, self.heat)
        self.assertFalse(report['validation']['safe'])
        with self.assertRaisesRegex(ValueError, 'integral cell or quota'):
            issue(require(report), bench())

    def test_rounded_cells_stay_inside_floor_ceiling_bounds(self):
        for source in self.sources.values():
            exact = projection.exact_grid(source)
            for mode in ('nearest', 'warm'):
                report = projection.evaluate(source, self.heat, mode)
                for row, cells in exact.items():
                    for expert, value in cells.items():
                        rounded = report['grid'][row][expert]
                        self.assertIn(rounded, (int(value),) if value.denominator == 1
                                      else (int(value), int(value) + 1))

    def test_warm_trades_error_for_hot_seats_but_never_breaks_a_bound(self):
        source = self.sources['split']
        near = projection.evaluate(source, self.heat, 'nearest')
        warm_report = projection.evaluate(source, self.heat, 'warm')
        self.assertGreater(
            Fraction(warm_report['quality']['absolute_error']),
            Fraction(near['quality']['absolute_error']))
        self.assertEqual(warm_report['quality']['retained_warm'], 2)
        self.assertTrue(warm_report['validation']['safe'])

    def test_margin_infeasibility_is_reported_without_raising(self):
        source = compile_source(sample('impossible'))
        exact = projection.exact_grid(source)
        grid, feasible = projection.integer_plan(source, exact, self.heat, 'nearest')
        self.assertFalse(feasible)
        self.assertFalse(projection.evaluate(source, self.heat)['validation']['safe'])

    def test_cell_level_conflict_rejects_the_whole_ticket(self):
        raw = sample('repacked')
        conflicting = next(entry for part in raw['parts'] for entry in part['entries']
                           if entry and entry['id'] == 'cn-a')
        conflicting['mass'] = '3/5'
        with self.assertRaisesRegex(ValueError, 'conflicting contribution cn-a'):
            compile_source(raw)


class TestAtomicSettlement(TestCase):
    def setUp(self):
        self.state = bench()
        self.source = compile_source(sample('control'))

    def _card(self, mode='nearest'):
        report = require(projection.evaluate(self.source, warm(self.state), mode))
        return issue(report, self.state)

    def test_full_swap_installs_without_temporary_spare_seat(self):
        self.assertEqual(grid(self.state), WARM_GRID)
        card = self._card()
        self.assertEqual(card['grid'], NEAREST_GRID)
        next_state, receipt = rack.transition(self.state, card)
        self.assertEqual(receipt['moved_seats'], 2)
        self.assertEqual(receipt['retained_warm'], 0)
        self.assertEqual(receipt['expert_load'], {'north': 1, 'south': 1})
        self.assertEqual(grid(next_state), NEAREST_GRID)
        # the settlement is atomic: no intermediate layout ever exists
        self.assertEqual(grid(self.state), WARM_GRID)

    def test_foreign_rack_wrong_epoch_and_wrong_topology_change_nothing(self):
        card = self._card()
        foreign = boot({**sample('rack'), 'rack': 'other'})
        with self.assertRaisesRegex(ValueError, 'another rack'):
            rack.transition(foreign, card)
        stale = {**self.state, 'epoch': 1, 'revision': 1, 'card': 'prior-card'}
        with self.assertRaisesRegex(ValueError, 'source epoch'):
            rack.transition(stale, card)
        changed_topology = {**self.state,
                            'topology': {'rows': {'copper': 1, 'linen': 1},
                                         'experts': {'north': 2, 'south': 0}}}
        with self.assertRaises(ValueError):
            rack.transition(changed_topology, card)
        self.assertEqual(grid(self.state), WARM_GRID)
        self.assertEqual(warm(self.state), WARM_GRID)

    def test_desk_rejects_invalid_install_without_partial_journal_writes(self):
        with Store.open(':memory:') as store:
            desk = Desk(store)
            desk.boot(sample('rack'))
            desk.capture(sample('control'))
            token = desk.publish('fixed', 'bench', 'nearest')['card']['card']
            before = desk.journal('bench')
            # a correctly signed card that names a different rack is stored,
            # then refused: no revision, event, seat or heat may move
            other_rack = boot({**sample('rack'), 'rack': 'other'})
            foreign_card = issue(require(projection.evaluate(
                compile_source(sample('control')), warm(other_rack), 'nearest')), other_rack)
            store.session.execute('INSERT INTO racks VALUES (?,?,?)',
                                  ('other', 0, '{}'))
            store.save_card(foreign_card)
            with self.assertRaisesRegex(ValueError, 'another rack'):
                desk.install('bench', foreign_card['card'])
            self.assertEqual(desk.journal('bench'), before)
            self.assertEqual(desk.board('bench')['grid'], WARM_GRID)
            # a stale source epoch is likewise refused without partial state
            stale_body = {key: value for key, value in foreign_card.items() if key != 'card'}
            stale_body['rack'] = 'bench'
            stale_body['from_epoch'] = 4
            stale_card = {**stale_body, 'card': sign(stale_body)}
            store.save_card(stale_card)
            with self.assertRaisesRegex(ValueError, 'source epoch'):
                desk.install('bench', stale_card['card'])
            self.assertEqual(desk.journal('bench'), before)
            self.assertEqual(desk.board('bench')['grid'], WARM_GRID)
            # the valid card still installs exactly once afterwards
            installed = desk.install('bench', token)
            self.assertFalse(installed['repeated'])
            self.assertTrue(desk.install('bench', token)['repeated'])


class TestRestartAndReceipts(TestCase):
    def _desk(self, store, mode):
        desk = Desk(store)
        desk.boot(sample('rack'))
        desk.capture(sample('whole'))
        card = desk.publish('seam', 'bench', mode)['card']
        desk.install('bench', card['card'])
        return desk, card

    def test_routes_warm_receipts_and_replay_across_processes(self):
        with TemporaryDirectory() as folder:
            db = Path(folder, 'restart.sqlite')
            with Store.open(db) as store:
                desk, card = self._desk(store, 'warm')
                first = {row: desk.route('bench', row, f'first-{row}')['route']
                         for row in ('copper', 'linen')}
            # reopen the journal as a fresh process would
            with Store.open(db) as store:
                desk = Desk(store)
                for row, receipt in first.items():
                    self.assertTrue(receipt['cache_hit'], 'warm card must keep the original caches')
                    replay = desk.route('bench', row, f'first-{row}')
                    self.assertTrue(replay['repeated'])
                    self.assertEqual(replay['route'], receipt)
                    self.assertEqual(desk.receipt('bench', f'first-{row}'), receipt)
                exported = desk.export('bench')
                self.assertEqual(exported['warm'], 2)
                self.assertEqual(exported['cold'], 0)
                self.assertEqual(exported['queues']['copper']['experts'], {'south': 1})
                self.assertEqual(exported['queues']['linen']['experts'], {'north': 1})
                audit = desk.audit('bench')
                self.assertTrue(audit['routes']['matches'])

    def test_nearest_card_routes_cold_then_warms_each_seat_once(self):
        with Store.open(':memory:') as store:
            desk, card = self._desk(store, 'nearest')
            copper = desk.route('bench', 'copper', 'copper-1')['route']
            linen = desk.route('bench', 'linen', 'linen-1')['route']
            self.assertFalse(copper['cache_hit'])
            self.assertFalse(linen['cache_hit'])
            self.assertEqual((copper['expert'], linen['expert']), ('north', 'south'))
            replay_copper = desk.route('bench', 'copper', 'copper-1')
            self.assertTrue(replay_copper['repeated'])
            self.assertFalse(replay_copper['route']['cache_hit'])
            second = desk.route('bench', 'copper', 'copper-2')['route']
            self.assertTrue(second['cache_hit'])
            self.assertEqual(second['seat'], copper['seat'])
            self.assertEqual(desk.export('bench')['warm'], 1)

    def test_one_publish_seals_one_objective_and_one_matrix(self):
        with Store.open(':memory:') as store:
            desk = Desk(store)
            desk.boot(sample('rack'))
            desk.capture(sample('whole'))
            near = desk.publish('seam', 'bench', 'nearest')['card']
            hot = desk.publish('seam', 'bench', 'warm')['card']
            self.assertNotEqual(near['card'], hot['card'])
            self.assertEqual(near['objective'], 'nearest')
            self.assertEqual(hot['objective'], 'warm')
            # republishing the same mode returns the same sealed card
            self.assertEqual(desk.publish('seam', 'bench', 'nearest')['card']['card'],
                             near['card'])
            self.assertEqual(len({near['card'], hot['card']}), 2)

    def test_fixed_swap_routes_both_queues_to_new_experts(self):
        with Store.open(':memory:') as store:
            desk = Desk(store)
            desk.boot(sample('rack'))
            desk.capture(sample('control'))
            token = desk.publish('fixed', 'bench', 'nearest')['card']['card']
            desk.install('bench', token)
            copper = desk.route('bench', 'copper', 'swap-copper')['route']
            linen = desk.route('bench', 'linen', 'swap-linen')['route']
            self.assertEqual((copper['expert'], linen['expert']), ('north', 'south'))
            self.assertEqual(grid(desk.state('bench')), NEAREST_GRID)
            self.assertEqual(desk.board('bench')['occupancy']['margins']['experts'],
                             {'north': 1, 'south': 1})
