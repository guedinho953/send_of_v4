"""Logo institucional embutido nos documentos (data URI).

Usar data URI evita depender de static/media quando o HTML é colado no
editor do Projudi (FCKeditor).
"""
import base64
from pathlib import Path

from django.conf import settings


def logo_data_uri():
    candidatos = []
    custom = getattr(settings, 'DOCUMENTO_LOGO_PATH', '')
    if custom:
        candidatos.append(Path(custom))
    candidatos.extend([
        Path(settings.BASE_DIR) / 'assets' / 'logo_tjba.png',
        Path(settings.BASE_DIR) / 'tjba.png',
        Path(settings.BASE_DIR) / 'assets' / 'tjba.png',
        Path(settings.BASE_DIR) / 'projudi' / 'brasao_tjba.png',
    ])
    for path in candidatos:
        try:
            if path.is_file() and path.stat().st_size > 0:
                dados = path.read_bytes()
                if dados[:8] == b'\x89PNG\r\n\x1a\n':
                    return (
                        'data:image/png;base64,'
                        + base64.b64encode(dados).decode('ascii')
                    )
        except Exception:
            continue
    return ''
