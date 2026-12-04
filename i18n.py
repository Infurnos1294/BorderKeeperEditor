"""English and Russian editor strings. In-game identifiers keep their spelling."""

import json
from pathlib import Path


language = 'en'


def tr(message, *values):
    translated = ENGLISH.get(message, message) if language == 'en' else message
    return translated.format(*values) if values else translated


ENGLISH = json.loads(Path(__file__).with_name('en.json').read_text(encoding='utf-8'))
