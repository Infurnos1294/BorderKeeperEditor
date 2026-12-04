"""Appearance presets and checks against the Border Keeper catalog."""

from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile

from i18n import tr


FACE_GROUPS = ('Face Style', 'Eyes', 'Brows', 'Mouth')
EYES_WITH_PUPILS = frozenset(('Arachna Eyes', 'Beady Eyes', 'Cyclopean Eyes', 'Eastern Eyes',
                             'Insectoid Eyes', 'Robot Eyes', 'Sharp Eyes'))


def missing_face_groups(character, catalog):
    # GetFace reads all five layers. Some eye genes provide their own pupil layer.
    statuses = set(character.get('statusEffects') or [])
    missing = [group for group in FACE_GROUPS if statuses.isdisjoint(catalog['genes'][group])]
    if statuses.isdisjoint(catalog['genes']['Sclera']) and statuses.isdisjoint(EYES_WITH_PUPILS):
        missing.append('Sclera')
    return missing


def palette_options(item, catalog):
    categories = catalog['clothing'].get(item, {}).get('paletteCategories')
    return tuple(index for index, palette in enumerate(catalog['palettes'])
                 if not categories or palette['category'] in categories)


def suggested_palette(item, catalog):
    options = palette_options(item, catalog)
    preferred = ('Classic Wash', 'Soft Morning')
    return next((index for name in preferred for index in options if catalog['palettes'][index]['name'] == name),
                options[0] if options else -1)


def relationship_with_player(character):
    return next((row for row in character.get('relationships') or []
                 if isinstance(row, dict) and row.get('id') == 'You'), None)


def set_player_trust(character, value):
    row = relationship_with_player(character)
    if row is not None:
        row['value'] = value
    else:
        if character.get('relationships') is None:
            character['relationships'] = []
        character['relationships'].append({'id': 'You', 'value': value})


def appearance_preset(character, catalog):
    genes = {gene for group in catalog['genes'].values() for gene in group}
    look = character['appearance']
    return deepcopy({
        'race': character['race'], 'personality': character.get('personality'), 'loadout': character.get('loadout'),
        'voicePitch': character.get('voicePitch', 1.0),
        'statusEffects': [gene for gene in character['statusEffects'] if gene in genes],
        'appearance': {key: look[key] for key in ('size', 'faceEmission', 'clothing', 'clothingPalettes') if key in look},
    })


def compatibility(character, catalog):
    issues = {}
    genes = catalog['genes']
    statuses = character.get('statusEffects') or []
    body = next((name for name in statuses if name in genes['Body']), None)
    race = character.get('race')
    allowed = catalog['racial'].get(race, {}).get(body)
    if body is None:
        issues['body'] = tr('Отсутствует ген типа тела.')
    for group in missing_face_groups(character, catalog):
        issues['face', group] = tr('Выберите {0}. Без этого слоя игра может прерывать реплики и реакции.', group)
    if race in catalog['racial'] and race not in statuses:
        issues['race'] = tr('Раса {0} отсутствует в statusEffects.', race)
    for group, names in genes.items():
        selected = [name for name in statuses if name in names]
        if len(selected) > 1:
            issues['duplicate-gene', group, tuple(selected)] = tr('В категории {0} несколько генов: {1}.', group, ', '.join(selected))
        if allowed and group != 'Body':
            outside = [name for name in selected if name not in allowed]
            if outside:
                issues['gene-pool', group, tuple(outside), race, body] = tr(
                    'Гены {0} вне списка генерации для {1} / {2}.', ', '.join(outside), race, body)

    appearance = character.get('appearance') or {}
    palettes = appearance.get('clothingPalettes') or []
    slots = {}
    for item in appearance.get('clothing') or []:
        info = catalog['clothing'].get(item)
        if not info:
            issues['unknown-item', item] = tr('Игровой предмет {0} отсутствует в каталоге.', item)
            continue
        slot = info['slot']
        if slot in slots:
            issues['duplicate-slot', slots[slot], item] = tr('Предметы {0} и {1} занимают один слот.', slots[slot], item)
        slots[slot] = item
        index = palettes[slot] if slot < len(palettes) else -1
        if index == -1 or index is None:
            continue
        if not isinstance(index, int) or not 0 <= index < len(catalog['palettes']):
            issues['palette-id', item, str(index)] = tr('{0}: палитра {1} отсутствует в игре.', item, index)
        elif index not in palette_options(item, catalog):
            issues['palette-category', item, index] = tr('{0}: палитра {1} вне списка для этого предмета.', item, catalog['palettes'][index]['name'])
    return issues


def read_settings(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_settings(path, data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            json.dump(data, file, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
