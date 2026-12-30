"""Krita's brushes, tips, patterns and palettes by name.

Krita never frees the list it makes when asked for one, about 0.1 MB for 150 brushes. So a list is
kept until something in Krita's own database of them has changed.
"""
from PyQt5.QtSql import QSqlDatabase, QSqlQuery

from krita import Krita

TABLES = {"preset": "paintoppresets", "brush": "brushes", "pattern": "patterns", "palette": "palettes"}
_kept = {}          # {kind: (state of the database, list)}


def ask(question, *values):
    """The rows Krita's database answers with, or None if it cannot be read. It is asked over Krita's own connection."""
    query = QSqlQuery(QSqlDatabase.database())
    query.setForwardOnly(True)
    query.prepare(question)
    for value in values:
        query.addBindValue(value)
    if not query.exec_():
        return None
    rows, columns = [], range(query.record().count())
    while query.next():
        rows.append(tuple(None if query.isNull(i) else query.value(i) for i in columns))
    return rows


def state(kind):
    return ask("""
        SELECT resources.id, resources.name, resources.md5sum FROM resources
        JOIN resource_types ON resource_types.id = resources.resource_type_id
        JOIN storages ON storages.id = resources.storage_id
        WHERE resource_types.name = ? AND resources.status = 1 AND storages.active = 1
        ORDER BY resources.id""", TABLES[kind])


def resources(kind):
    """{name: resource} of one kind."""
    now = state(kind)
    if now is None:
        return Krita.instance().resources(kind)
    if kind not in _kept or _kept[kind][0] != now:
        _kept[kind] = now, Krita.instance().resources(kind)
    return _kept[kind][1]
