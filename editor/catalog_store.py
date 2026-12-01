import json

from station_http import json_text


def create_catalog_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS pages (
        page_id TEXT PRIMARY KEY, name TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS revisions (
        revision_id TEXT PRIMARY KEY,
        page_id TEXT NOT NULL REFERENCES pages(page_id),
        content TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS paper_profiles (
        profile_id TEXT PRIMARY KEY, snapshot TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS editions (
        edition_id TEXT PRIMARY KEY, snapshot TEXT NOT NULL
    )''')


def insert_page_row(db, page_id, name):
    db.execute('INSERT INTO pages (page_id, name) VALUES (?, ?)', (page_id, name))


def load_page_row(db, page_id):
    return db.execute('SELECT page_id, name FROM pages WHERE page_id = ?', (page_id,)).fetchone()


def insert_revision_row(db, revision_id, page_id, content):
    db.execute('INSERT INTO revisions VALUES (?, ?, ?)', (revision_id, page_id, content))


def load_revision_row(db, revision_id):
    return db.execute('SELECT * FROM revisions WHERE revision_id = ?', (revision_id,)).fetchone()


def insert_profile_default(db, profile_id, snapshot):
    db.execute('''INSERT INTO paper_profiles VALUES (?, ?)
        ON CONFLICT(profile_id) DO NOTHING''', (profile_id, json_text(snapshot)))


def load_profile_row(db, profile_id):
    row = db.execute('SELECT snapshot FROM paper_profiles WHERE profile_id = ?', (profile_id,)).fetchone()
    return json.loads(row['snapshot']) if row is not None else None


def insert_edition_snapshot(db, edition_id, snapshot):
    db.execute('INSERT INTO editions VALUES (?, ?)', (edition_id, json_text(snapshot)))


def load_edition_snapshot(db, edition_id):
    row = db.execute('SELECT snapshot FROM editions WHERE edition_id = ?', (edition_id,)).fetchone()
    return json.loads(row['snapshot']) if row is not None else None
