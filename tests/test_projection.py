from fractions import Fraction
from unittest import TestCase

from seatweave.capture.service import compile_source
from seatweave.projection import contracts, service
from seatweave.rack.contracts import warm
from tests.fixtures import NEAR, TOPOLOGY, WARM, capture_doc, commissioning, contribution


class TestProjection(TestCase):
    def test_integer_capture_gets_exact_safe_grid(self):
        source = compile_source(capture_doc())
        value = service.evaluate(source,warm(commissioning()))
        self.assertTrue(value['validation']['safe'])
        self.assertEqual(value['grid'],NEAR)
        self.assertEqual(value['quality']['absolute_error'],'0')
        self.assertIs(contracts.require(value),value)

    def test_bounds_reject_grid_even_with_correct_margins(self):
        exact = {row:{expert:Fraction(value) for expert,value in cells.items()} for row,cells in NEAR.items()}
        check = contracts.validate(TOPOLOGY,exact,WARM)
        self.assertFalse(check['safe'])
        self.assertEqual(len(check['outside_cells']),4)
        self.assertEqual(check['quota_delta']['rows'],{'copper':0,'linen':0})

    def test_missing_integer_row_cannot_publish(self):
        source = compile_source(capture_doc(parts={'one':[contribution('a','copper','north',1)]}))
        with self.assertRaises(ValueError):
            contracts.require(service.evaluate(source,warm(commissioning())))
        self.assertFalse(service.room(source)['margin_ranges']['rows']['linen']['within_cell_ranges'])

    def test_scores_show_conflicting_warm_and_error_objectives(self):
        ideal = {'copper':{'north':Fraction(9,10),'south':Fraction(1,10)},
                 'linen':{'north':Fraction(1,10),'south':Fraction(9,10)}}
        minimum = contracts.quality(TOPOLOGY,ideal,NEAR,WARM)
        stay = contracts.quality(TOPOLOGY,ideal,WARM,WARM)
        self.assertEqual((minimum['absolute_error'],stay['absolute_error']),('2/5','18/5'))
        self.assertEqual(contracts.compare_scores(minimum,stay),
                         {'relationship':'tradeoff','error_change':'16/5','warm_change':2})

    def test_explanation_and_constraint_room_are_exact(self):
        source = compile_source(capture_doc())
        value = service.evaluate(source,warm(commissioning()))
        cell = service.explanation(source,value,'copper','north')
        self.assertEqual(cell['cell_interval'],[1,1])
        self.assertEqual(cell['error'],'0')
        self.assertEqual(service.room(source)['unfilled']['experts'],{'north':0,'south':0})

    def test_compare_equal_and_invalid_modes(self):
        source = compile_source(capture_doc())
        heat = warm(commissioning())
        value = service.evaluate(source,heat)
        self.assertTrue(service.difference(value,value)['same_grid'])
        self.assertEqual(contracts.violations_summary(value)['unfilled_seats'],{'rows':0,'experts':0})
        with self.assertRaisesRegex(ValueError,'mode must be'):
            service.evaluate(source,heat,'combined')
