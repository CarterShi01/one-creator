"""Execution domain adapter helpers over Hermes kanban_db."""

import contextlib

import hermes_native


kb = hermes_native.kb()


def open_connection(board=None, db_path=None, kb_module=None):
    module = kb_module or kb
    path = module.Path(db_path) if db_path else None
    return module.connect_closing(path, board=board)


@contextlib.contextmanager
def open_or_reuse(board, db_path, conn, kb_module=None):
    if conn is not None:
        yield conn
    else:
        with open_connection(board, db_path, kb_module=kb_module) as owned:
            yield owned


def label(board=None, db_path=None, kb_module=None):
    if board:
        return board
    if db_path:
        return "(db_path)"
    module = kb_module or kb
    return module.get_current_board()
