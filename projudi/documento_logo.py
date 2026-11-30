"""Logo do TJBA em data URI para documentos gerados."""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from django.conf import settings


@lru_cache(maxsize=1)
def logo_data_uri() -> str:
    caminho = Path(settings.BASE_DIR) / 'projudi' / 'brasao_tjba.png'
    try:
        dados = caminho.read_bytes()
    except Exception:
        return ''
    return 'data:image/png;base64,' + base64.b64encode(dados).decode('ascii')
