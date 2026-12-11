from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json
import sqlite3
import subprocess
import sys

from seatweave.desk import Desk
from seatweave.http import apply, query
from seatweave.journal.service import Store
from seatweave.runtime import decode
from tests.fixtures import boot_doc, capture_doc, commissioning


class TestJournal(TestCase):
    def setUp(self):
        self.store = self.enterContext(Store.open(':memory:'))
        self.desk = Desk(self.store)

    def test_rolls_back_rack_state_when_event_write_fails(self):
        state = commissioning()
        with self.store.writer():
            self.store.boot(state)
            self.store.commit_event({**state,'revision':1},'route','once',{'first':True})
        replacement = {**state,'revision':2}
        with self.assertRaises(sqlite3.IntegrityError):
            with self.store.writer():
                self.store.commit_event(replacement,'route','once',{'second':True})
        self.assertEqual(self.store.rack('bench')['revision'],1)
        self.assertEqual(self.store.event('bench','route','once'),{'first':True})
        self.assertTrue(self.store.continuity('bench')['complete'])

    def test_install_and_route_share_revision_order_and_are_idempotent(self):
        self.desk.boot(boot_doc())
        self.desk.capture(capture_doc())
        token = self.desk.publish('integer','bench')['card']['card']
        landed = self.desk.install('bench',token)
        route = self.desk.route('bench','copper','x')
        self.assertEqual(self.desk.install('bench',token)['installation'],landed['installation'])
        self.assertTrue(self.desk.route('bench','copper','x')['repeated'])
        self.assertEqual(self.desk.receipt('bench','x'),route['route'])
        self.assertEqual([row['kind'] for row in self.store.checkpoints('bench')],['install','route'])
        self.assertTrue(self.desk.audit('bench')['routes']['matches'])

    def test_source_label_conflict_keeps_previous_capture(self):
        before = self.desk.capture(capture_doc())['source']
        altered = capture_doc()
        altered['parts'][0]['entries'][0]['mass'] = 2
        with self.assertRaisesRegex(ValueError,'other logical evidence'):
            self.desk.capture(altered)
        self.assertEqual(self.desk.evidence('integer'),before)
        self.assertEqual(self.desk.health()['counts']['captures'],1)

    def test_cli_restart_reads_active_card_and_physical_receipt(self):
        with TemporaryDirectory() as folder:
            db = Path(folder,'runtime.sqlite')
            command = [sys.executable,'-m','seatweave','--db',str(db)]
            demo = subprocess.run([*command,'demo'],check=True,capture_output=True,text=True)
            result = json.loads(demo.stdout)
            saved = subprocess.run([*command,'receipt',result['rack'],'query-copper'],check=True,capture_output=True,text=True)
            self.assertEqual(json.loads(saved.stdout),result['routes'][0])
        self.assertEqual(result['export']['requests'],2)

    def test_http_route_uses_real_shared_store_and_rejects_extra_fields(self):
        with TemporaryDirectory() as folder:
            db = Path(folder,'api.sqlite')
            apply(db,'/boot',{'document':boot_doc()})
            apply(db,'/capture',{'document':capture_doc()})
            publication = apply(db,'/publish',{'capture':'integer','rack':'bench'})
            apply(db,'/install',{'rack':'bench','card':publication['card']['card']})
            actual = apply(db,'/route',{'rack':'bench','row':'copper','request':'q'})
            self.assertEqual(query(db,'/export/bench')['routes'],[actual['route']])
            self.assertTrue(query(db,'/healthz')['healthy'])
            with self.assertRaisesRegex(ValueError,'unexpected request fields'):
                apply(db,'/route',{'rack':'bench','row':'copper','request':'q','unknown':0})
        with self.assertRaisesRegex(ValueError,'duplicate JSON key'):
            decode(b'{"rack":"a","rack":"b"}')

    def test_receipt_page_is_ordered_by_persisted_revision(self):
        self.desk.boot(boot_doc())
        for identity in ('x','y','z'):
            self.desk.route('bench','copper',identity)
        first = self.desk.route_page('bench',0,2)
        rest = self.desk.route_page('bench',first['next_after'],2)
        self.assertEqual([item['request'] for item in first['receipts']+rest['receipts']],['x','y','z'])
        self.assertIsNone(rest['next_after'])
        self.assertEqual(self.store.continuity('bench')['routes'],3)

    def test_portable_archive_import_is_idempotent(self):
        self.desk.boot(boot_doc())
        self.desk.capture(capture_doc())
        token = self.desk.publish('integer','bench')['card']['card']
        raw = self.desk.wire(token)
        with Store.open(':memory:') as other:
            isolated = Desk(other)
            isolated.boot(boot_doc())
            isolated.capture(capture_doc())
            first = isolated.accept_wire('bench',raw)
            second = isolated.accept_wire('bench',raw)
            self.assertFalse(first['repeated'])
            self.assertTrue(second['repeated'])
            self.assertEqual(isolated.card(token),self.desk.card(token))
            self.assertTrue(isolated.archive_check(token,raw)['preserved'])
