from unittest import TestCase

from seatweave.capture import contracts, service
from tests.fixtures import capture_doc, contribution


class TestCapture(TestCase):
    def test_rational_input_canonicalizes_exact_values(self):
        self.assertEqual(contracts.exact('4/10'),contracts.exact('0.400'))
        self.assertEqual(str(contracts.exact('+3/7')),'3/7')
        for bad in ('-1','1/0',0.4,True,'513'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                contracts.exact(bad)

    def test_repacketization_and_padding_preserve_evidence_identity(self):
        first,second = capture_doc()['parts'][0]['entries']
        orig = service.compile_source(capture_doc())
        repacked = capture_doc(parts={'y':[second,None],'x':[first],
                                      'z':[{**second,'mass':'10/10'}],'padding':[]})
        result = service.compile_source(repacked)
        self.assertEqual(result['source'],orig['source'])
        self.assertEqual(result['entries'],orig['entries'])
        self.assertEqual(result['transport'],{'fragments':4,'padding':1,'repeats':1})
        self.assertEqual(service.trace(result,'b')['fragments'],['y','z'])

    def test_conflicting_logical_contributions_do_not_compile(self):
        first = contribution('shared','copper','north',1)
        conflict = {**first,'expert':'south'}
        with self.assertRaisesRegex(ValueError,'conflicting contribution shared'):
            service.compile_source(capture_doc(parts={'one':[first],'two':[conflict]}))

    def test_duplicate_transport_label_conflict_is_rejected(self):
        original = capture_doc()
        old = original['parts'][0]
        original['parts'].append({'part':old['part'],'entries':[]})
        with self.assertRaisesRegex(ValueError,'label reused'):
            contracts.read(original)

    def test_exact_cell_and_lineage_explain_logical_contributors(self):
        original = capture_doc(parts={'stage-a':[contribution('a','copper','north','1/3')],
                                    'stage-b':[contribution('b','copper','north','2/3')]})
        chosen = service.compile_source(original)
        self.assertEqual(service.tally(chosen,'copper','north')['contributions'],['a','b'])
        self.assertEqual(service.tally(chosen,'copper','north')['mass'],'1')
        self.assertEqual(service.describe(chosen)['quota_delta']['rows']['linen'],'-1')

    def test_corrupt_source_digest_and_ownership_fail_load(self):
        document = service.compile_source(capture_doc())
        self.assertIs(service.check_source(document),document)
        self.assertEqual(service.fragment_use(document)['contributing_fragments']['one']['adopted'],2)
        with self.assertRaisesRegex(ValueError,'digest mismatch'):
            service.check_source({**document,'source':'other'})
        with self.assertRaisesRegex(ValueError,'lacks transport'):
            service.check_source({**document,'owners':{}})
