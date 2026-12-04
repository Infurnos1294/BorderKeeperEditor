"""Read and update Border Keeper 1.1 character records."""

from i18n import tr

from copy import deepcopy
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from editor_features import missing_face_groups, suggested_palette


def encode(value, *, indent=2):
    return json.dumps(value, ensure_ascii=False, indent=indent, allow_nan=False)


def read_json(raw):
    def reject_constant(value):
        raise ValueError(tr('Некорректное число JSON {0}.', value))

    return json.loads(raw, parse_constant=reject_constant)


def replace_genes(character, edits, groups):
    statuses = list(character.get('statusEffects') or [])
    for group, selection in edits.items():
        options = set(groups[group])
        same = [value for value in statuses if value in options]
        if same == ([selection] if selection else []):
            continue
        index = next((i for i, value in enumerate(statuses) if value in options), len(statuses))
        statuses = [value for value in statuses if value not in options]
        if selection:
            statuses.insert(index, selection)
    character['statusEffects'] = statuses


def replace_status(character, previous, current, options):
    if previous == current:
        return
    statuses = list(character.get('statusEffects') or [])
    known = set(options) | {previous, current}
    index = next((i for i, value in enumerate(statuses) if value in known), len(statuses))
    statuses = [value for value in statuses if value not in known]
    if current:
        statuses.insert(index, current)
    character['statusEffects'] = statuses


def outfit_items(items, catalog):
    slots = {}
    for name in items or []:
        clothing = catalog.get(name)
        if clothing:
            slots[clothing['slot']] = name
    return slots


def change_outfit(appearance, changes, catalog):
    current = list(appearance.get('clothing') or [])
    preferred = list(appearance.get('preferredOutfitItems') or [])
    palettes = list(appearance.get('clothingPalettes') or [])
    affixes = list(appearance.get('clothingAffixes') or [])
    for array, empty in ((preferred, ''), (palettes, -1), (affixes, None)):
        array.extend([empty] * max(0, 10 - len(array)))
    known = outfit_items(current, catalog)
    for slot, (item, palette) in changes.items():
        previous = known.get(slot, '')
        if item != previous:
            index = next((i for i, name in enumerate(current) if catalog.get(name, {}).get('slot') == slot), len(current))
            current = [name for name in current if catalog.get(name, {}).get('slot') != slot]
            if item:
                current.insert(index, item)
            preferred[slot] = item
            affixes[slot] = {'level': 0, 'affixes': []} if item else None
        palettes[slot] = palette
    appearance.update(clothing=current, clothingPalettes=palettes,
                      clothingAffixes=affixes, preferredOutfitItems=preferred)


def make_character(identity, name, last_name, race, body, catalog, template=None, shape=None):
    defaults = {
        'Body Shape': shape or 'Average', 'Skin Color': 'Fair Skin', 'Skin': 'Smooth Skin',
        'Hair': 'Classy Short Hair' if body == 'Male' else 'Medium Bob',
        'Hair Color': 'Brown Hair', 'Eye Color': 'Brown Eyes', 'Eyes': 'Pretty Eyes',
        'Sclera': 'White Sclera', 'Brows': 'Pretty Brows', 'Face Shape': 'Normal Face', 'Face Style': 'Freckles A',
        'Mouth': 'Pretty Mouth', 'Ears': 'Human Ears', 'Tone': 'Normal Tone', 'Voice': 'Soft Voice',
        'Shoulders': 'Normal Shoulders', 'Hips': 'Normal Hips', 'Waist': 'Normal Waist',
        'Butt': 'Average Butt', 'Breasts': 'Medium Breasts', 'Nipples': 'Medium Nipples',
        'Body Hair': 'Shaved', 'Anus': 'Normal Anus', 'Vagina': 'Normal Vagina',
        'Penis': 'Average Penis', 'Balls': 'Average Balls', 'Body Cover': '', 'Arms': '',
        'Hands': '', 'Head Side': '', 'Horns': '', 'Legs': '', 'Quirk': '', 'Tail': '', 'Wings': '',
    }
    genes = catalog['genes']
    appearance = {'size': 0.0, 'clothingAffixes': [None] * 10, 'clothingPalettes': [-1] * 10,
                  'clothing': [], 'storedClothing': [], 'preferredOutfitItems': [''] * 10, 'faceEmission': 0.0}
    if template is None:
        allowed = set(catalog['racial'][race][body])
        statuses = []
        for group, preferred in defaults.items():
            available = [item for item in genes[group] if item in allowed]
            if available:
                statuses.append(preferred if preferred in available else available[0])
        personality = 'Goofy'
        loadout = 'H_Casual'
        clothes = {catalog['clothing'][item]['slot']: (item, suggested_palette(item, catalog))
                   for item in ('Hoodie', 'Jeans', 'Sneakers')}
    else:
        known_genes = {item for group, items in genes.items() if group != 'Body' for item in items}
        statuses = [item for item in template.get('statusEffects', []) if item in known_genes]
        personality = template.get('personality') or 'Goofy'
        loadout = template.get('loadout') or 'H_Casual'
        original = template['appearance']
        appearance.update(size=original.get('size', 0.0), faceEmission=original.get('faceEmission', 0.0))
        palettes = original.get('clothingPalettes') or []
        clothes = {slot: (item, palettes[slot] if slot < len(palettes) else -1)
                   for slot, item in outfit_items(original.get('clothing'), catalog['clothing']).items()}
    change_outfit(appearance, clothes, catalog['clothing'])
    moods = {'Health': 100, 'Energy': 10, 'Mind': 10, 'Lust': 0, 'Immunity': 100,
             'Oxygen': 100, 'Nausea': 0, 'Nutrition': 100, 'Urine': 0, 'Social': 100,
             'Hygiene': 100, 'Relation': 0, 'Anus Condition': 100, 'Vagina Condition': 100, 'Cum Filling': 0}
    return {
        'id': identity, 'name': name, 'lastName': last_name, 'race': race, 'faction': None, 'icon': None,
        'appearance': appearance, 'position': dict(x=0.0, y=0.0, z=0.0, rotX=0.0, rotY=0.0, rotZ=0.0, rotW=1.0),
        'personality': personality, 'flags': [], 'isPlayer': False,
        'moodValues': [{'name': key, 'value': float(value)} for key, value in moods.items()],
        'statusEffects': list(dict.fromkeys([body, race, *statuses, personality])), 'bound': False,
        'currentActivity': None, 'lore': [], 'tickDelay': 0.0, 'loadout': loadout,
        'interests': {'interests': [], 'revealed': []}, 'voicePitch': template.get('voicePitch', 1.0) if template else 1.0,
        'level': 1, 'levelUpUnspentPoints': 0, 'experience': 0, 'learnedAbilities': [], 'weapon': None,
        'weaponAffixes': {'level': 0, 'affixes': []}, 'bag': None,
        'detailedData': {'faction': None, 'height': 0.0, 'weight': 0.0, 'isGagged': False},
        'relationships': [{'id': 'You', 'value': 16.0}],
    }


def make_contact(identity, clock):
    # Match the game's empty phone record and the timestamp set on a card import.
    return {
        'id': identity, 'age': 25, 'job': None, 'weight': 0, 'reason': -1, 'pressure': None,
        'knowsAge': False, 'knowsJob': False, 'knowsReason': False, 'knowsPressure': False, 'fetish': None,
        'visits': 0, 'lastVisit': -1, 'furthestTier': 0, 'climaxes': 0, 'treatment': 0.0, 'blocked': False,
        'spots': [], 'chat': [], 'awaitingReply': False, 'pending': None, 'unread': 0, 'request': None,
        'lastNudeAsk': -1, 'pendingNude': -1, 'lastContact': clock, 'lastPoke': -1, 'lastInvite': -1,
        'annoyedDay': -1, 'ghostedDay': -1, 'lapsed': False, 'pendingAwait': False, 'initiated': [],
    }


class SaveFile:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.original = self.path.read_bytes()
        self.data = read_json(self.original)
        if not isinstance(self.data, dict) or not any(self.records()):
            raise ValueError(tr('В файле нет playerCharacter или контактов Border Keeper.'))
        self.baseline = deepcopy(self.data)
        self.drafts = {}

    def records(self):
        player = self.data.get('playerCharacter')
        if isinstance(player, dict) and isinstance(player.get('id'), str):
            yield ('playerCharacter', None), player
        phonebook = self.data.get('phoneBook') or []
        if isinstance(phonebook, list):
            for index, character in enumerate(phonebook):
                if isinstance(character, dict) and isinstance(character.get('id'), str):
                    yield ('phoneBook', index), character

    def record(self, key):
        collection, index = key
        return self.data[collection] if index is None else self.data[collection][index]

    def contact(self, key):
        if key[0] == 'playerCharacter':
            return None, None
        identity = self.record(key)['id']
        for index, info in enumerate(self.data.get('contacts') or []):
            if isinstance(info, dict) and info.get('id') == identity:
                return index, info
        return None, None

    def add_contact(self, name, last_name, race, body, catalog, template=None, shape=None):
        name, last_name = name.strip(), last_name.strip()
        if not name or len(name) > 40 or len(last_name) > 40:
            raise ValueError(tr('Укажите имя и используйте до 40 символов в имени и фамилии.'))
        if race not in catalog['racial'] or body not in catalog['racial'][race]:
            raise ValueError(tr('Укажите доступную расу и тип тела.'))
        phonebook = self.data.get('phoneBook')
        contacts = self.data.get('contacts')
        if any(value is not None and not isinstance(value, list) for value in (phonebook, contacts)):
            raise ValueError(tr('phoneBook и contacts должны быть массивами.'))
        identity = str(uuid4())
        character = make_character(identity, name, last_name, race, body, catalog, template, shape)
        contact = make_contact(identity, self.data.get('clock', 0))
        phonebook = [] if phonebook is None else phonebook
        contacts = [] if contacts is None else contacts
        key = ('phoneBook', len(phonebook))
        phonebook.append(character)
        contacts.append(contact)
        self.data.update(phoneBook=phonebook, contacts=contacts)
        self.drafts[identity] = deepcopy((character, contact))
        return key

    def remove_draft(self, key):
        index, _ = self.contact(key)
        identity = self.record(key)['id']
        if identity not in self.drafts:
            raise ValueError(tr('Удаление доступно для новых черновиков.'))
        self.data['phoneBook'].pop(key[1])
        self.data['contacts'].pop(index)
        del self.drafts[identity]
        if not self.data['phoneBook'] and self.baseline.get('phoneBook') is None:
            if 'phoneBook' in self.baseline:
                self.data['phoneBook'] = None
            else:
                del self.data['phoneBook']
        if not self.data['contacts'] and self.baseline.get('contacts') is None:
            if 'contacts' in self.baseline:
                self.data['contacts'] = None
            else:
                del self.data['contacts']

    def update(self, key, character, contact=None):
        previous = self.record(key)
        if not isinstance(character, dict) or character.get('id') != previous.get('id'):
            raise ValueError(tr('ID персонажа должен совпадать с исходным.'))
        if character.get('isPlayer') != previous.get('isPlayer'):
            raise ValueError(tr('Поле isPlayer должно совпадать с исходным.'))
        if not isinstance(character.get('statusEffects'), list) or not all(isinstance(s, str) for s in character['statusEffects']):
            raise ValueError(tr('statusEffects должен содержать массив строк.'))
        if not isinstance(character.get('appearance'), dict):
            raise ValueError(tr('appearance должен содержать объект JSON.'))
        contact_index, old_contact = self.contact(key)
        if contact is not None and (old_contact is None or not isinstance(contact, dict) or contact.get('id') != old_contact['id']):
            raise ValueError(tr('ID контакта должен совпадать с исходным.'))
        collection, index = key
        if index is None:
            self.data[collection] = character
            changed_look = any(previous.get(field) != character.get(field) for field in ('appearance', 'race', 'statusEffects'))
            if changed_look and 'officerCustom' in self.data:
                self.data['officerCustom'] = True
                self.data['officerPending'] = False
        else:
            self.data[collection][index] = character
        if contact is not None:
            self.data['contacts'][contact_index] = contact

    @property
    def changed(self):
        return self.data != self.baseline

    def make_bytes(self):
        if not self.changed:
            return self.original
        text = encode(self.data)
        if b'\r\n' in self.original:
            text = text.replace('\n', '\r\n')
        if self.original.endswith(b'\n'):
            text += '\r\n' if self.original.endswith(b'\r\n') else '\n'
        return text.encode('utf-8-sig' if self.original.startswith(b'\xef\xbb\xbf') else 'utf-8')

    def write(self, destination, catalog=None):
        dest = Path(destination).resolve()
        in_place = dest == self.path
        if in_place and not self.changed:
            return None
        if in_place and dest.read_bytes() != self.original:
            raise ValueError(tr('Сейв изменился после открытия. Откройте свежий файл и повторите правки.'))
        if catalog is not None:
            records = [self.baseline.get('playerCharacter'), *(self.baseline.get('phoneBook') or [])]
            previous = {record['id']: record for record in records if isinstance(record, dict) and 'id' in record}
            for _, character in self.records():
                if character == previous.get(character['id']):
                    continue
                missing = missing_face_groups(character, catalog)
                if missing:
                    name = ' '.join(filter(None, (character.get('name'), character.get('lastName')))) or character['id']
                    raise ValueError(tr('Для {0} выберите {1} на вкладке внешности. Эти слои нужны для реплик в игре.', name, ', '.join(missing)))
        patch = self.make_bytes()
        read_json(patch)
        old = self.original if in_place else (dest.read_bytes() if dest.exists() else None)
        backup = None
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=dest.name + '.', suffix='.tmp', delete=False) as file:
                temp = Path(file.name)
                file.write(patch)
                file.flush()
                os.fsync(file.fileno())
            if old is not None:
                if dest.read_bytes() != old:
                    raise ValueError(tr('Файл назначения изменился во время записи.'))
                stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
                backup = dest.with_name(f'{dest.name}.before-editor-{stamp}.bak')
                with backup.open('xb') as file:
                    file.write(old)
                    file.flush()
                    os.fsync(file.fileno())
                if dest.read_bytes() != old:
                    raise ValueError(tr('Файл назначения изменился во время записи.'))
            elif dest.exists():
                raise ValueError(tr('Файл назначения появился во время записи.'))
            os.replace(temp, dest)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        if in_place:
            self.original = patch
            self.baseline = deepcopy(self.data)
            self.drafts.clear()
        return backup
