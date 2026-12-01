from press.runs import read_run
from press.sheet_register import list_batch_sheets
from press.spoilage import is_spoiled


def select_batch_members(db, batch_id):
    read_run(db, batch_id)
    return tuple(sheet for sheet in list_batch_sheets(db, batch_id)
                 if sheet.impression is not None and not is_spoiled(db, sheet.paper_id))
