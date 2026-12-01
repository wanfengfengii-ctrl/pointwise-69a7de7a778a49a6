from press.sheet_register import register_sheet_identity


def create_spoilage_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS spoiled_sheets (
        paper_id TEXT PRIMARY KEY REFERENCES registered_sheets(paper_id)
    )''')


def mark_spoiled(db, batch_id, paper_id):
    sheet = register_sheet_identity(db, batch_id, paper_id)
    db.execute('''INSERT INTO spoiled_sheets VALUES (?)
        ON CONFLICT(paper_id) DO NOTHING''', (sheet.paper_id,))
    return sheet


def is_spoiled(db, paper_id):
    return db.execute('SELECT 1 FROM spoiled_sheets WHERE paper_id = ?', (paper_id,)).fetchone() is not None
