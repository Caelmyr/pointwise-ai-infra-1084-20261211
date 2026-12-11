"""Versioned storage for immutable cards and ordered rack events."""


SCHEMA_VERSION = 1
SCHEMA = '''
CREATE TABLE IF NOT EXISTS captures (
    name TEXT PRIMARY KEY,
    digest TEXT NOT NULL UNIQUE,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS racks (
    name TEXT PRIMARY KEY,
    revision INTEGER NOT NULL CHECK (revision >= 0),
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cards (
    digest TEXT PRIMARY KEY,
    capture TEXT NOT NULL REFERENCES captures(name),
    rack TEXT NOT NULL REFERENCES racks(name),
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    rack TEXT NOT NULL REFERENCES racks(name),
    revision INTEGER NOT NULL CHECK (revision > 0),
    kind TEXT NOT NULL CHECK (kind IN ('install','route')),
    token TEXT NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY (rack,revision),
    UNIQUE (rack,kind,token)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS card_destination ON cards (rack,digest);
'''


def version(db):
    return db.execute('PRAGMA user_version').fetchone()[0]


def setup(db):
    installed = version(db)
    if installed not in (0,SCHEMA_VERSION):
        raise ValueError(f'unsupported journal format {installed}')
    if installed==0:
        db.executescript(f'BEGIN IMMEDIATE;\n{SCHEMA}\nPRAGMA user_version={SCHEMA_VERSION};\nCOMMIT;')


def health(db):
    db_state = [row[0] for row in db.execute('PRAGMA quick_check')]
    dangling = [list(row) for row in db.execute('PRAGMA foreign_key_check')]
    counts = {table:db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
              for table in ('captures','racks','cards','events')}
    return {'healthy':db_state==['ok'] and not dangling,'sqlite':db_state,'dangling':dangling,
            'schema':version(db),'counts':counts}
