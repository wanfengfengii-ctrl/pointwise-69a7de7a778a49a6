from dataclasses import asdict, dataclass

from station_http import BusinessError, fields, identifier, integer, invalid, json_text


@dataclass(frozen=True)
class RecallNotice:
    recall_id: str
    batch_id: str
    paper_id: str
    record_id: int


def parse_recall_notice(value):
    fields(value, 'recall_id', 'batch_id', 'paper_id', 'record_id')
    try:
        return RecallNotice(identifier(value['recall_id']), identifier(value['batch_id']),
                            identifier(value['paper_id']), integer(value['record_id']))
    except BusinessError as error:
        raise invalid() from error


def notice_to_record(notice):
    return asdict(notice)


def canonical_notice(notice):
    return json_text(asdict(notice))
