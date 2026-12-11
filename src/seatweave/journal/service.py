"""Transactional interface for the capture and rack journal."""

from contextlib import closing, contextmanager
import json
import sqlite3

from ..topology.contracts import encoded
from .contracts import health, setup


class Store:
    def __init__(self, session):
        self.session = session

    @classmethod
    @contextmanager
    def open(cls, address):
        with closing(sqlite3.connect(address,isolation_level=None,timeout=3)) as session:
            session.execute('PRAGMA foreign_keys=ON')
            setup(session)
            yield cls(session)

    @contextmanager
    def writer(self):
        self.session.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.session.commit()
        except BaseException:
            self.session.rollback()
            raise

    @contextmanager
    def reader(self):
        self.session.execute('BEGIN')
        try:
            yield
        finally:
            self.session.rollback()

    def single(self, expression, args):
        item = self.session.execute(expression,args).fetchone()
        return json.loads(item[0]) if item else None

    def capture(self, name):
        return self.single('SELECT body FROM captures WHERE name=?',(name,))

    def save_capture(self, source):
        self.session.execute('INSERT INTO captures VALUES (?,?,?)',
                             (source['capture'],source['source'],encoded(source)))

    def rack(self,name):
        return self.single('SELECT body FROM racks WHERE name=?',(name,))

    def boot(self,state):
        self.session.execute('INSERT INTO racks VALUES (?,?,?)',(state['rack'],state['revision'],encoded(state)))

    def card(self, identity):
        return self.single('SELECT body FROM cards WHERE digest=?',(identity,))

    def save_card(self, document):
        values = document['card'],document['capture'],document['rack'],encoded(document)
        self.session.execute('INSERT INTO cards VALUES (?,?,?,?)',values)

    def event(self, rack, kind, token):
        return self.single('SELECT body FROM events WHERE rack=? AND kind=? AND token=?',(rack,kind,token))

    def commit_event(self, state, kind, token, event):
        revision = state['revision']
        rack = state['rack']
        updated = self.session.execute('UPDATE racks SET revision=?,body=? WHERE name=? AND revision=?',
                                       (revision,encoded(state),rack,revision-1)).rowcount
        if updated!=1:
            raise ValueError('rack revision was already consumed')
        self.session.execute('INSERT INTO events VALUES (?,?,?,?,?)',(rack,revision,kind,token,encoded(event)))

    def history(self,rack,kind):
        query = 'SELECT body FROM events WHERE rack=? AND kind=? ORDER BY revision'
        return [json.loads(row[0]) for row in self.session.execute(query,(rack,kind))]

    def checkpoints(self, name):
        query = '''SELECT e.revision,e.kind,e.token FROM events e WHERE e.rack=? ORDER BY e.revision'''
        return [{'revision':revision,'kind':kind,'token':token}
                for revision,kind,token in self.session.execute(query,(name,))]

    def catalogue(self):
        racks = self.session.execute('SELECT name,revision FROM racks ORDER BY name')
        captures = self.session.execute('SELECT name,digest FROM captures ORDER BY name')
        return {'racks':[{'rack':name,'revision':revision} for name,revision in racks],
                'captures':[{'capture':name,'source':source} for name,source in captures]}

    def health(self):
        return health(self.session)

    def slice(self,name,kind,after,limit):
        query = '''SELECT body,revision FROM events
                   WHERE rack=? AND kind=? AND revision>? ORDER BY revision LIMIT ?'''
        got = self.session.execute(query,(name,kind,after,limit+1)).fetchall()
        records = [json.loads(row[0]) for row in got[:limit]]
        if len(got)>limit:
            next_after = got[limit-1][1]
        else:
            next_after = None
        total = self.session.execute('SELECT count(*) FROM events WHERE rack=? AND kind=? AND revision>?',
                                     (name,kind,after)).fetchone()[0]
        return {'receipts':records,'next_after':next_after,'matched':total}

    def continuity(self,name):
        row = self.session.execute('SELECT revision FROM racks WHERE name=?',(name,)).fetchone()
        if row is None:
            raise LookupError(f'unknown rack {name}')
        revision = row[0]
        totals = self.session.execute('''SELECT count(*),min(revision),max(revision)
                                      FROM events WHERE rack=?''',(name,)).fetchone()
        count,first,last = totals
        complete = (count==0 and revision==0) or (first==1 and count==last==revision)
        kinds = {kind:number for kind,number in self.session.execute(
            'SELECT kind,count(*) FROM events WHERE rack=? GROUP BY kind',(name,))}
        return {'rack':name,'complete':complete,'revision':revision,'events':count,
                'first':first,'last':last,'installs':kinds.get('install',0),'routes':kinds.get('route',0)}
