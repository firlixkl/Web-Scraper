import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ojeador import bd  # noqa: E402


@pytest.fixture
def conn(monkeypatch, tmp_path):
    monkeypatch.setenv("OJEADOR_BD", str(tmp_path / "prueba.db"))
    with bd.conectar() as c:
        yield c
