from unittest import TestCase

from seatweave.capture.service import compile_source
from seatweave.media import contracts, service
from tests.fixtures import NEAR, capture_doc, commissioning, ticket


class TestMedia(TestCase):
    def test_canonical_export_round_trip_binds_card(self):
        native = ticket()
        outer = service.wire(native)
        self.assertEqual(service.unwire(outer),native)
        self.assertEqual(service.describe(native)['seats'],2)
        with self.assertRaisesRegex(ValueError,'canonical'):
            service.unwire({**outer,'document':' '+outer['document']})

    def test_digest_and_destination_are_both_verified(self):
        native = ticket()
        with self.assertRaisesRegex(ValueError,'checksum'):
            contracts.inspect({**native,'card':'wrong'})
        with self.assertRaisesRegex(ValueError,'another rack'):
            contracts.check_destination(native,'backup',native['topology'])
        self.assertEqual(contracts.read_identity(native)['from_epoch'],0)

    def test_portable_card_validates_original_cell_evidence(self):
        native = ticket()
        source = compile_source(capture_doc())
        assert native['source']==source['source']
        result = service.accept(service.wire(native),source,commissioning())
        self.assertTrue(result['verification']['safe'])
        with self.assertRaisesRegex(ValueError,'different capture'):
            service.accept(service.wire(native),compile_source(capture_doc('other')),commissioning())

    def test_stale_card_has_status_and_cannot_be_received_for_active_epoch(self):
        native = ticket()
        state = {**commissioning(),'epoch':1}
        self.assertEqual(contracts.destination_status(native,state)['state'],'stale')
        with self.assertRaisesRegex(ValueError,'source epoch'):
            service.accept(service.wire(native),compile_source(capture_doc()),state)

    def test_slot_preview_gives_portable_device_address(self):
        native = ticket()
        slices = service.slices(native)
        self.assertEqual(slices['rows'][0]['intervals'],[{'expert':'north','from_seat':0,'until_seat':1}])
        self.assertEqual(service.seat(native,'linen',0)['expert'],'south')
        self.assertEqual(service.footprint(native,'north')['by_queue'],{'copper':1})
        with self.assertRaisesRegex(ValueError,'seat index'):
            service.seat(native,'copper',1)

    def test_accepted_archive_stays_immutable_and_explains_changes(self):
        native = ticket()
        self.assertTrue(service.verify_retained(native,native)['preserved'])
        incoming = {key:value for key,value in native.items() if key!='card'}
        incoming['from_epoch'] = 1
        unrelated = {**incoming,'card':contracts.sign(incoming)}
        with self.assertRaisesRegex(ValueError,'different card'):
            service.verify_retained(native,unrelated)
        view = service.change_preview(native,commissioning())
        self.assertEqual(view['changed_rows'],[])
        self.assertEqual(view['plan']['rows'],{row:sum(cols.values()) for row,cols in NEAR.items()})
