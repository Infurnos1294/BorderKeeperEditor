"""Border Keeper 1.1 character editor for Windows."""

from copy import deepcopy
import ctypes
from pathlib import Path
import math
import queue
import random
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import i18n
from i18n import tr
from editor_features import FACE_GROUPS, appearance_preset, compatibility, palette_options, read_settings, relationship_with_player, set_player_trust, suggested_palette, write_settings
from preview import Preview
from savefile import SaveFile, change_outfit, encode, make_character, outfit_items, read_json, replace_genes, replace_status


BUNDLE = Path(__file__).resolve().parent
FROZEN = getattr(sys, 'frozen', False)
HERE = Path(sys.executable).resolve().parent if FROZEN else BUNDLE
CAT = read_json((BUNDLE / 'catalog.json').read_bytes())
DATA = 'Border Keeper_Data'
DEFAULT_SAVE = Path(DATA) / 'Saves' / 'border.json'
SETTINGS = HERE / 'editor-settings.json'
EMPTY = '—'
BG, SURFACE, INSET = '#14191f', '#1d252e', '#10151b'
INK, MUTED, ACCENT, BORDER = '#eef1f5', '#a8b5c3', '#b9f4b4', '#36424e'

GENE_GROUPS = {
    'Лицо и волосы': {'Hair': 'Причёска', 'Hair Color': 'Цвет волос', 'Eye Color': 'Цвет глаз',
                      'Eyes': 'Форма глаз', 'Sclera': 'Склера', 'Brows': 'Брови', 'Face Shape': 'Форма лица',
                      'Face Style': 'Особенности лица', 'Mouth': 'Рот', 'Ears': 'Уши',
                      'Lipstick': 'Помада', 'Makeup': 'Макияж', 'Head Side': 'Боковые детали головы'},
    'Телосложение': {'Skin Color': 'Цвет кожи', 'Skin': 'Кожа', 'Tone': 'Тонус',
                     'Shoulders': 'Плечи', 'Hips': 'Бёдра', 'Waist': 'Талия', 'Butt': 'Ягодицы',
                     'Breasts': 'Грудь', 'Nipples': 'Соски', 'Body Hair': 'Волосы на теле', 'Body Cover': 'Покров тела'},
    'Особенности расы': {'Horns': 'Рога и антенны', 'Tail': 'Хвост', 'Wings': 'Крылья', 'Arms': 'Руки',
                          'Hands': 'Кисти', 'Legs': 'Ноги', 'Quirk': 'Особая черта'},
    'Анатомия и голос': {'Voice': 'Голос', 'Anus': 'Анус', 'Balls': 'Яички', 'Penis': 'Пенис', 'Vagina': 'Вагина'},
}
SLOTS = ('Голова', 'Аксессуар', 'Верх', 'Низ', 'Верх белья', 'Низ белья', 'Обувь')
BODY_VALUES = CAT['genes']['Body']
PALETTE_VALUES = [EMPTY, *(f'{index} · {value["name"]}' for index, value in enumerate(CAT['palettes']))]
NULLABLE = ('faction', 'weapon', 'loadout', 'detailedData.faction')
POSES = {'Стойка': 'Idle', 'Рука на бедре': 'KA_Idle43_HandOnHip', 'Стойка 2': 'Posing_Standing2',
         'Задумчивость': 'Thinking', 'Боевая стойка': 'Idle_Combat'}
FACES = {'Нейтральное': 'Normal', 'Улыбка': 'Happy', 'Грусть': 'Sad', 'Злость': 'Angry', 'Растерянность': 'Scared'}


def get_at(record, path):
    for key in path.split('.'):
        record = record.get(key) if isinstance(record, dict) else None
    return record


def set_at(record, path, value):
    keys = path.split('.')
    for key in keys[:-1]:
        if not isinstance(record.get(key), dict):
            record[key] = {}
        record = record[key]
    record[keys[-1]] = value


def label_for(character):
    return ' '.join(filter(None, (character.get('name'), character.get('lastName')))) or tr('Без имени')


def unique(values):
    return tuple(dict.fromkeys(values))


class Editor:
    def __init__(self, root):
        self.root = root
        self.settings = read_settings(SETTINGS)
        i18n.language = self.settings.get('language', 'en')
        self.presets = self.settings.get('presets') if isinstance(self.settings.get('presets'), dict) else {}
        self.save = None
        self.active = None
        self.rows = []
        self.fields, self.genes, self.slots, self.moods = {}, {}, {}, {}
        self.preview = None
        self.preview_cancel = None
        self.preview_debounce = None
        self.preview_sequence = 0
        self.preview_shown = 0
        self.preview_model = None
        self.preview_view = None
        self.preview_deadline = 0
        self.photo = None
        self.yaw = 0
        self.zoom = 1.0
        self.drag_x = None
        self.game = next((p for p in (HERE.parent, HERE, Path.cwd()) if (p / 'Border Keeper.exe').is_file()), None)
        root.title(tr('Border Keeper · Редактор персонажей'))
        root.geometry('1340x790')
        root.minsize(1000, 620)
        root.configure(background=BG)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind('<Control-o>', lambda _: self.open())
        root.bind('<Control-s>', lambda _: self.write())
        self.style()
        self.layout()
        if len(sys.argv) > 1:
            self.open(Path(sys.argv[1]))
        elif self.game and (self.game / DEFAULT_SAVE).is_file():
            self.open(self.game / DEFAULT_SAVE)

    def style(self):
        style = ttk.Style(self.root)
        style.theme_use('clam')
        style.configure('.', background=BG, foreground=INK, font=('Segoe UI', 10), bordercolor=BORDER,
                        lightcolor=BG, darkcolor=BG, troughcolor=INSET, focuscolor=ACCENT)
        style.configure('TButton', background=SURFACE, padding=(11, 6), borderwidth=1)
        style.map('TButton', background=[('active', '#344451'), ('disabled', BG)], foreground=[('disabled', MUTED)])
        style.configure('Accent.TButton', background=ACCENT, foreground=INSET, bordercolor=ACCENT, padding=(13, 7))
        style.map('Accent.TButton', background=[('active', '#d2fbd0'), ('disabled', SURFACE)])
        style.configure('TEntry', fieldbackground=INSET, insertcolor=INK, padding=(6, 4))
        style.configure('TCombobox', fieldbackground=INSET, background=SURFACE, arrowcolor=INK, padding=(5, 3))
        style.map('TCombobox', fieldbackground=[('readonly', INSET)], foreground=[('readonly', INK)])
        style.configure('TNotebook', tabmargins=(0, 0, 0, 0), borderwidth=0)
        style.configure('TNotebook.Tab', padding=(10, 7), background=SURFACE)
        style.map('TNotebook.Tab', background=[('selected', INSET)], foreground=[('selected', ACCENT)])
        style.configure('Title.TLabel', font=('Segoe UI Semibold', 22))
        style.configure('Heading.TLabel', font=('Segoe UI Semibold', 13), foreground=ACCENT)
        style.configure('Muted.TLabel', foreground=MUTED)
        self.root.option_add('*TCombobox*Listbox.background', SURFACE)
        self.root.option_add('*TCombobox*Listbox.foreground', INK)
        self.root.option_add('*TCombobox*Listbox.selectBackground', '#416055')

    def layout(self):
        shell = self.shell = ttk.Frame(self.root, padding=(22, 16, 22, 12))
        shell.pack(fill='both', expand=True)
        top = ttk.Frame(shell)
        top.pack(fill='x', pady=(0, 15))
        ttk.Label(top, text='Border Keeper 1.1', style='Title.TLabel').pack(side='left')
        self.locale = tk.StringVar(value='Русский' if i18n.language == 'ru' else 'English')
        language = ttk.Combobox(top, textvariable=self.locale, values=('English', 'Русский'), state='readonly', width=8)
        language.pack(side='right', padx=(9, 0))
        language.bind('<<ComboboxSelected>>', self.change_language)
        ttk.Button(top, text=tr('Сохранить копию…'), command=lambda: self.write(copy=True)).pack(side='right', padx=(6, 0))
        ttk.Button(top, text=tr('Записать в сейв'), style='Accent.TButton', command=self.write).pack(side='right', padx=(6, 0))
        ttk.Button(top, text=tr('Открыть сейв…'), command=self.open).pack(side='right')

        area = ttk.Panedwindow(shell, orient='horizontal')
        area.pack(fill='both', expand=True)
        left, middle, right = (ttk.Frame(area, padding=pad) for pad in ((0, 0, 12, 0), (6, 0), (12, 0, 0, 0)))
        for pane, weight in ((left, 0), (middle, 3), (right, 2)):
            area.add(pane, weight=weight)
        ttk.Label(left, text=tr('Персонажи'), style='Heading.TLabel').pack(anchor='w', pady=(1, 8))
        self.characters = tk.Listbox(left, width=24, height=10, background=INSET, foreground=INK,
                                      selectbackground='#416055', selectforeground=INK, exportselection=False,
                                      highlightthickness=1, highlightbackground=BORDER, relief='flat', font=('Segoe UI', 10))
        self.characters.pack(fill='both', expand=True)
        self.characters.bind('<<ListboxSelect>>', self.select)
        ttk.Button(left, text=tr('+ Новый персонаж…'), style='Accent.TButton', command=self.new_character).pack(fill='x', pady=(9, 0))
        ttk.Button(left, text=tr('Пресеты…'), command=self.preset_dialog).pack(fill='x', pady=(5, 0))
        ttk.Button(left, text=tr('Проверить совместимость'), command=self.check_compatibility).pack(fill='x', pady=(5, 0))
        self.remove_button = ttk.Button(left, text=tr('Удалить черновик'), command=self.remove_draft)
        self.remove_button.pack(fill='x', pady=(5, 0))
        self.remove_button.state(['disabled'])
        ttk.Button(left, text=tr('Сбросить изменения'), command=self.reset).pack(fill='x', pady=(5, 0))

        self.title = ttk.Label(middle, text=tr('Редактор персонажей'), style='Heading.TLabel')
        self.title.pack(anchor='w', pady=(1, 8))
        self.tabs = ttk.Notebook(middle)
        self.tabs.pack(fill='both', expand=True)
        self.pages = {}
        for name in ('Профиль', 'Внешность', 'Одежда', 'Параметры', 'Контакт', 'JSON'):
            tab = ttk.Frame(self.tabs)
            self.tabs.add(tab, text=tr(name))
            self.pages[name] = self.scroll_frame(tab)

        ttk.Label(right, text=tr('Живой предпросмотр'), style='Heading.TLabel').pack(anchor='w', pady=(1, 8))
        self.image = tk.Canvas(right, background=INSET, highlightthickness=1, highlightbackground=BORDER, width=320, height=210)
        self.image.pack(fill='both', expand=True)
        self.image_item = self.image.create_image(160, 105)
        self.image_text = self.image.create_text(160, 105, text=tr('Включите 3D для предпросмотра'),
                                                 fill=MUTED, font=('Segoe UI', 10), justify='center')
        self.image.bind('<Configure>', self.center_preview)
        self.image.bind('<ButtonPress-1>', self.begin_drag)
        self.image.bind('<B1-Motion>', self.rotate_drag)
        self.image.bind('<MouseWheel>', self.zoom_preview)
        buttons = ttk.Frame(right)
        buttons.pack(fill='x', pady=(8, 0))
        ttk.Button(buttons, text='↶', width=3, command=lambda: self.rotate(-35)).pack(side='left', padx=(0, 5))
        self.preview_button = ttk.Button(buttons, text=tr('Включить 3D'), command=self.toggle_preview)
        self.preview_button.pack(side='left', expand=True, fill='x')
        ttk.Button(buttons, text='↷', width=3, command=lambda: self.rotate(35)).pack(side='left', padx=(5, 0))
        self.shot = tk.StringVar(value=tr('Весь рост'))
        ttk.Combobox(right, textvariable=self.shot, values=(tr('Весь рост'), tr('Портрет')), state='readonly').pack(fill='x', pady=(5, 0))
        self.pose = self.preview_selector(right, tr('Поза'), POSES)
        self.face = self.preview_selector(right, tr('Выражение'), FACES)
        self.preview_status = ttk.Label(right, text=tr('Модель и материалы игры'), style='Muted.TLabel', wraplength=310)
        self.preview_status.pack(fill='x', pady=(6, 0))
        self.path_label = ttk.Label(shell, text=tr('Откройте border.json'), style='Muted.TLabel')
        self.path_label.pack(fill='x', pady=(9, 0))
        self.status = ttk.Label(shell, text='', style='Muted.TLabel')
        self.status.pack(fill='x')

    @staticmethod
    def preview_selector(parent, label, options):
        row = ttk.Frame(parent)
        row.pack(fill='x', pady=(5, 0))
        ttk.Label(row, text=tr(label)).pack(side='left', padx=(0, 7))
        variable = tk.StringVar(value=tr(next(iter(options))))
        ttk.Combobox(row, textvariable=variable, values=tuple(map(tr, options)), state='readonly', width=15).pack(side='right', fill='x', expand=True)
        return variable

    def change_language(self, _):
        code = 'ru' if self.locale.get() == 'Русский' else 'en'
        if code == i18n.language:
            return
        if self.active is not None and not self.commit():
            self.locale.set('Русский' if i18n.language == 'ru' else 'English')
            return
        old_tab = self.tabs.index(self.tabs.select())
        shot = self.shot.get() == tr('Весь рост')
        pose = next((name for name in POSES if tr(name) == self.pose.get()), next(iter(POSES)))
        face = next((name for name in FACES if tr(name) == self.face.get()), next(iter(FACES)))
        i18n.language = code
        self.root.unbind_all('<MouseWheel>')
        self.shell.destroy()
        self.photo = None
        self.layout()
        self.root.title(tr('Border Keeper · Редактор персонажей'))
        self.shot.set(tr('Весь рост' if shot else 'Портрет'))
        self.pose.set(tr(pose))
        self.face.set(tr(face))
        self.tabs.select(old_tab)
        if self.save is not None:
            self.path_label.configure(text=str(self.save.path))
            self.show_record(self.active)
        if self.preview is not None:
            self.preview_button.configure(text=tr('Остановить 3D'))
            self.image.itemconfigure(self.image_text, text=tr('Запуск Unity…'))
            self.preview_shown = 0
        self.settings['language'] = code
        self.store_settings()

    def store_settings(self):
        try:
            write_settings(SETTINGS, self.settings)
            return True
        except OSError as exc:
            messagebox.showerror(tr('Настройки редактора'), str(exc), parent=self.root)
            return False

    def note(self, page, row, message):
        ttk.Label(self.pages[page], text=tr(message), style='Muted.TLabel', wraplength=415, justify='left'
                  ).grid(row=row, column=0, columnspan=3, sticky='w', pady=(6, 8))

    def scroll_frame(self, tab):
        canvas = tk.Canvas(tab, background=BG, borderwidth=0, highlightthickness=0, width=470, height=1)
        scrollbar = ttk.Scrollbar(tab, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        frame = ttk.Frame(canvas, padding=(10, 12, 10, 12))
        frame.columnconfigure(1, weight=1)
        window = canvas.create_window((0, 0), window=frame, anchor='nw')
        frame.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda event: canvas.itemconfigure(window, width=event.width))
        tab.bind('<Enter>', lambda _: self.root.bind_all('<MouseWheel>', lambda e: canvas.yview_scroll(-int(e.delta / 120), 'units')))
        tab.bind('<Leave>', lambda _: self.root.unbind_all('<MouseWheel>'))
        return frame

    def open(self, path=None):
        if self.save and not self.allow_discard():
            return
        if path is None:
            path = filedialog.askopenfilename(title=tr('Открыть сохранение'), filetypes=[(tr('Сохранения'), '*.json *.bak'), (tr('Все файлы'), '*.*')])
        if not path:
            return
        try:
            self.save = SaveFile(path)
        except (ValueError, OSError) as exc:
            messagebox.showerror(tr('Открытие сохранения'), str(exc), parent=self.root)
            return
        if not self.game:
            game = self.save.path.parent.parent.parent
            if (game / 'Border Keeper.exe').is_file():
                self.game = game
        self.active = None
        self.rows = [key for key, _ in self.save.records()]
        self.path_label.configure(text=str(self.save.path))
        self.show_record(self.rows[0])
        self.status.configure(text=tr('Загружено персонажей: {0}', len(self.rows)))

    def refresh_list(self):
        index = self.rows.index(self.active)
        self.characters.delete(0, tk.END)
        for key in self.rows:
            record = self.save.record(key)
            prefix = tr('Игрок · ') if key[0] == 'playerCharacter' else '+ ' if record['id'] in self.save.drafts else ''
            self.characters.insert(tk.END, prefix + label_for(record))
        self.characters.selection_set(index)
        self.characters.see(index)

    def select(self, _):
        chosen = self.characters.curselection()
        if not chosen or self.rows[chosen[0]] == self.active:
            return
        if self.commit():
            self.show_record(self.rows[chosen[0]])
        else:
            self.refresh_list()

    def new_character(self):
        if self.save is None:
            messagebox.showinfo(tr('Новый персонаж'), tr('Сначала откройте сейв для нового контакта.'), parent=self.root)
            return
        if not self.commit():
            return
        source = self.save.record(self.active)
        window = tk.Toplevel(self.root, background=BG)
        window.title(tr('Новый персонаж'))
        window.transient(self.root)
        window.resizable(False, False)
        window.grab_set()
        panel = ttk.Frame(window, padding=16)
        panel.pack(fill='both', expand=True)
        name, surname = tk.StringVar(), tk.StringVar()
        race, body = tk.StringVar(value='Human'), tk.StringVar(value='Female')
        shape = tk.StringVar()
        blank, copy = tr('С нуля'), tr('Внешность выбранного')
        templates = {copy: source, **{tr('Пресет: {0}', name): value for name, value in self.presets.items()}}
        source_choice = tk.StringVar(value=blank)
        for row, (label, variable, values) in enumerate(((tr('Имя'), name, None), (tr('Фамилия'), surname, None),
                                                        (tr('Раса'), race, tuple(CAT['racial'])), (tr('Тип тела'), body, BODY_VALUES))):
            ttk.Label(panel, text=label).grid(row=row, column=0, sticky='w', padx=(0, 15), pady=4)
            control = (ttk.Entry(panel, textvariable=variable, width=30) if values is None else
                       ttk.Combobox(panel, textvariable=variable, values=values, state='readonly', width=28))
            control.grid(row=row, column=1, sticky='ew', pady=4)
            if row == 0:
                control.focus_set()
            elif row == 2:
                race_field = control
            elif row == 3:
                body_field = control

        ttk.Label(panel, text=tr('Фигура')).grid(row=4, column=0, sticky='w', pady=4)
        shape_field = ttk.Combobox(panel, textvariable=shape, state='readonly', width=28)
        shape_field.grid(row=4, column=1, sticky='ew', pady=4)
        ttk.Label(panel, text=tr('Основа')).grid(row=5, column=0, sticky='w', pady=4)
        chooser = ttk.Combobox(panel, textvariable=source_choice, values=(blank, *templates), state='readonly', width=28)
        chooser.grid(row=5, column=1, sticky='ew', pady=4)

        def choices(*_):
            allowed = CAT['racial'].get(race.get(), {}).get(body.get(), [])
            values = [value for value in CAT['genes']['Body Shape'] if value in allowed]
            shape_field.configure(values=values)
            if shape.get() not in values:
                shape.set(next((value for value in ('Petite', 'Shortstack', 'Average') if value in values), values[0] if values else ''))

        def template_changed(_):
            template = templates.get(source_choice.get())
            for entry in (race_field, body_field, shape_field):
                entry.state(['disabled'] if template else ['!disabled'])
            if template:
                statuses = template['statusEffects']
                race.set(template.get('race') or 'Human')
                body.set(next((value for value in statuses if value in BODY_VALUES), 'Female'))
                shape.set(next((value for value in statuses if value in CAT['genes']['Body Shape']), ''))

        chooser.bind('<<ComboboxSelected>>', template_changed)
        race_field.bind('<<ComboboxSelected>>', choices)
        body_field.bind('<<ComboboxSelected>>', choices)
        choices()

        def create():
            try:
                key = self.save.add_contact(name.get(), surname.get(), race.get(), body.get(), CAT,
                                            templates.get(source_choice.get()), shape.get())
            except ValueError as exc:
                messagebox.showerror(tr('Новый персонаж'), str(exc), parent=window)
                return
            window.destroy()
            self.rows = [key for key, _ in self.save.records()]
            self.show_record(key)
            self.status.configure(text=tr('Черновик создан. Чтобы добавить его в игру, запишите сейв.'))

        ttk.Label(panel, text=tr('Petite и Shortstack меняют пропорции ног там, где их поддерживает раса.'),
                  style='Muted.TLabel', wraplength=320).grid(row=6, column=0, columnspan=2, sticky='w', pady=5)
        ttk.Button(panel, text=tr('Создать черновик'), style='Accent.TButton', command=create).grid(row=7, column=1, sticky='e', pady=(6, 0))
        window.bind('<Return>', lambda _: create())
        window.bind('<Escape>', lambda _: window.destroy())

    def preset_dialog(self):
        if not self.commit():
            return
        window = tk.Toplevel(self.root, background=BG)
        window.title(tr('Пресеты внешности'))
        window.transient(self.root)
        window.grab_set()
        panel = ttk.Frame(window, padding=14)
        panel.pack(fill='both', expand=True)
        ttk.Label(panel, text=tr('Пресеты хранят внешность и одежду. Они доступны при создании следующего персонажа.'),
                  style='Muted.TLabel', wraplength=360).pack(anchor='w', pady=(0, 10))
        value = tk.StringVar()
        picker = ttk.Combobox(panel, textvariable=value, state='readonly', values=tuple(sorted(self.presets)))
        picker.pack(fill='x', pady=(0, 8))
        if self.presets:
            picker.current(0)

        def save():
            name = simpledialog.askstring(tr('Сохранить пресет'), tr('Название пресета'), parent=window)
            if not name or not name.strip():
                return
            name = name.strip()
            if name in self.presets and not messagebox.askyesno(tr('Сохранить пресет'), tr('Заменить пресет с этим названием?'), parent=window):
                return
            self.presets[name] = appearance_preset(self.save.record(self.active), CAT)
            self.settings['presets'] = self.presets
            if self.store_settings():
                picker.configure(values=tuple(sorted(self.presets)))
                value.set(name)
                self.status.configure(text=tr('Пресет сохранён: {0}', name))

        def apply():
            template = self.presets.get(value.get())
            if template is None:
                return
            character = deepcopy(self.save.record(self.active))
            race = template['race']
            body = next((gene for gene in template['statusEffects'] if gene in BODY_VALUES), 'Female')
            seed = make_character(character['id'], character['name'], character['lastName'], race, body, CAT, template)
            replace_status(character, character.get('race'), race, CAT['racial'])
            character['race'] = race
            for group, values in CAT['genes'].items():
                chosen = [gene for gene in seed['statusEffects'] if gene in values]
                replace_genes(character, {group: chosen[-1] if chosen else ''}, CAT['genes'])
            look = character['appearance']
            outfit = seed['appearance']
            current = outfit_items(look.get('clothing'), CAT['clothing'])
            selected = outfit_items(outfit.get('clothing'), CAT['clothing'])
            updates = {slot: (selected.get(slot, ''), outfit['clothingPalettes'][slot]) for slot in current.keys() | selected.keys()}
            change_outfit(look, updates, CAT['clothing'])
            look.update(size=outfit['size'], faceEmission=outfit['faceEmission'])
            character.update(loadout=seed['loadout'], voicePitch=seed['voicePitch'])
            self.save.update(self.active, character)
            window.destroy()
            self.show_record(self.active)
            self.status.configure(text=tr('Внешность из пресета применена в редакторе.'))

        controls = ttk.Frame(panel)
        controls.pack(fill='x')
        ttk.Button(controls, text=tr('Сохранить текущий образ…'), command=save).pack(side='left')
        ttk.Button(controls, text=tr('Применить'), command=apply).pack(side='right', padx=(6, 0))

    def check_compatibility(self):
        if not self.commit():
            return
        issues = compatibility(self.save.record(self.active), CAT)
        if not issues:
            messagebox.showinfo(tr('Совместимость'), tr('По игровому каталогу замечаний нет.'), parent=self.root)
            return
        self.text_window(tr('Совместимость'), tr('Проверка по игровому каталогу. Редкие комбинации могут работать в игре.'),
                         '\n'.join(issues.values()))

    def remove_draft(self):
        if self.active is None or self.save.record(self.active)['id'] not in self.save.drafts:
            return
        if not messagebox.askyesno(tr('Удалить черновик'), tr('Убрать нового персонажа из редактора?'), parent=self.root):
            return
        index = self.rows.index(self.active)
        self.save.remove_draft(self.active)
        self.rows = [key for key, _ in self.save.records()]
        self.active = None
        self.show_record(self.rows[min(index, len(self.rows) - 1)])
        self.status.configure(text=tr('Черновик удалён.'))

    def show_record(self, key):
        previous = self.active
        self.active = key
        character = self.save.record(key)
        _, contact = self.save.contact(key)
        self.title.configure(text=label_for(character))
        self.refresh_list()
        draft = character['id'] in self.save.drafts
        self.remove_button.state(['!disabled'] if draft else ['disabled'])
        if previous != key:
            self.yaw = 0
            self.zoom = 1.0
        self.fields, self.genes, self.slots, self.moods = {}, {}, {}, {}
        for page in self.pages.values():
            for child in page.winfo_children():
                child.destroy()
        bodies = character.get('statusEffects') or []
        self.gene('Профиль', 0, 'Body', tr('Тип тела'), bodies)
        self.gene('Профиль', 1, 'Body Shape', tr('Фигура'), bodies)
        self.note('Профиль', 2, 'Пропорции модели меняются геном фигуры. Для более компактного телосложения попробуйте Petite или Shortstack, если они доступны. Рост в анкете — отдельное поле записи.')
        for row, (path, label, options) in enumerate((
            ('name', tr('Имя'), None), ('lastName', tr('Фамилия'), None), ('race', tr('Раса'), CAT['racial']),
            ('personality', tr('Характер'), CAT['personalities']), ('faction', tr('Фракция'), CAT['factions']),
            ('voicePitch', tr('Высота голоса'), None), ('appearance.size', tr('Коэффициент size'), None),
            ('appearance.faceEmission', tr('Свечение лица'), None), ('detailedData.height', tr('Рост в анкете (м)'), None),
            ('detailedData.weight', tr('Вес в данных'), None), ('detailedData.faction', tr('Фракция в анкете'), CAT['factions']),
            ('detailedData.isGagged', tr('Кляп'), ('false', 'true')), ('bound', tr('Связан'), ('false', 'true')),
        ), start=3):
            self.field('Профиль', row, path, label, character, options)
        self.fields['race'][0].trace_add('write', lambda *_: self.filter_genes())
        self.genes['Body'][0].trace_add('write', lambda *_: self.filter_genes())
        self.appearance_page(bodies)
        self.wardrobe(character)
        self.attributes(character)
        self.contact_page(contact)
        self.json_page(key)
        watched = [entry[0] for name, entry in self.fields.items() if name == 'race' or name.startswith('appearance.')]
        watched.extend(var for var, _, _ in self.genes.values())
        watched.extend(var for slot in self.slots.values() for var in slot[:2])
        for variable in watched:
            variable.trace_add('write', self.queue_preview)
        self.queue_preview()

    def field(self, page, row, path, label, data, options=None, kind='character'):
        old = get_at(data, path)
        value = '' if old is None else str(old).lower() if isinstance(old, bool) else str(old)
        frame = self.pages[page]
        ttk.Label(frame, text=tr(label)).grid(row=row, column=0, sticky='w', padx=(0, 12), pady=4)
        variable = tk.StringVar(value=value)
        if options is None:
            widget = ttk.Entry(frame, textvariable=variable)
        else:
            widget = ttk.Combobox(frame, textvariable=variable, values=unique(('', *options, value)))
        widget.grid(row=row, column=1, columnspan=2, sticky='ew', pady=4)
        self.fields['contact.' + path if kind == 'contact' else path] = variable, old, value, label
        return widget

    def gene(self, page, row, group, label, statuses):
        frame = self.pages[page]
        values = CAT['genes'][group]
        current = next((status for status in reversed(statuses) if status in values), EMPTY)
        ttk.Label(frame, text=tr(label)).grid(row=row, column=0, sticky='w', padx=(0, 12), pady=4)
        var = tk.StringVar(value=current)
        options = values if group == 'Body' or group in FACE_GROUPS else (EMPTY, *values)
        control = ttk.Combobox(frame, textvariable=var, values=options, state='readonly')
        control.grid(row=row, column=1, sticky='ew', pady=4)
        self.genes[group] = var, current, control
        if any(value in CAT['shades'] for value in values):
            swatch = tk.Label(frame, width=3, relief='flat', background=CAT['shades'].get(current, BG))
            swatch.grid(row=row, column=2, padx=(8, 0))
            var.trace_add('write', lambda *_: swatch.configure(background=CAT['shades'].get(var.get(), BG)))

    def appearance_page(self, statuses):
        frame = self.pages['Внешность']
        self.all_genes = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text=tr('Все варианты, включая варианты других рас'), variable=self.all_genes,
                        command=self.filter_genes).grid(row=0, column=0, columnspan=3, sticky='w')
        ttk.Button(frame, text=tr('Случайные гены'), command=self.randomize).grid(row=1, column=0, columnspan=2, sticky='w', pady=7)
        self.note('Внешность', 2, 'Оформление лица, глаза, брови и рот нужны игре для мимики и реплик.')
        row = 3
        for section, groups in GENE_GROUPS.items():
            ttk.Label(frame, text=tr(section), style='Heading.TLabel').grid(row=row, column=0, columnspan=3, sticky='w', pady=(10, 3))
            row += 1
            for group, label in groups.items():
                self.gene('Внешность', row, group, label, statuses)
                row += 1
        self.filter_genes()

    def filter_genes(self):
        race = self.fields['race'][0].get()
        body = self.genes['Body'][0].get()
        allowed = set(CAT['racial'].get(race, {}).get(body, []))
        for group, (var, _, widget) in self.genes.items():
            if group == 'Body':
                continue
            options = CAT['genes'][group]
            if allowed and not self.all_genes.get():
                options = [name for name in options if name in allowed or name == var.get()]
            if group in FACE_GROUPS:
                widget.configure(values=options or CAT['genes'][group])
            else:
                widget.configure(values=(EMPTY, *options))

    def randomize(self):
        for group, (var, _, widget) in self.genes.items():
            options = [name for name in widget['values'] if name != EMPTY]
            if group != 'Body' and var.get() != EMPTY and options:
                var.set(random.choice(options))

    def wardrobe(self, character):
        page = self.pages['Одежда']
        look = character.get('appearance') or {}
        inventory = outfit_items(look.get('clothing'), CAT['clothing'])
        colors = look.get('clothingPalettes') or []
        ttk.Label(page, text=tr('Комплект из игры')).grid(row=0, column=0, sticky='w', padx=(0, 10))
        preset = tk.StringVar(value=character.get('loadout') or '')
        ttk.Combobox(page, textvariable=preset, values=tuple(sorted(CAT['loadouts']))).grid(row=0, column=1, sticky='ew')
        ttk.Button(page, text=tr('Примерить'), command=lambda: self.apply_outfit(preset.get())).grid(row=0, column=2, padx=(5, 0))
        for col, title in enumerate((tr('Слот'), tr('Предмет'), tr('Палитра'))):
            ttk.Label(page, text=tr(title), style='Muted.TLabel').grid(row=1, column=col, sticky='w', pady=(14, 3))
        for slot, title in enumerate(SLOTS):
            ttk.Label(page, text=tr(title)).grid(row=slot+2, column=0, sticky='w', padx=(0, 9), pady=5)
            items = sorted(name for name, info in CAT['clothing'].items() if info['slot'] == slot)
            old_item = inventory.get(slot, EMPTY)
            old_color = colors[slot] if len(colors) > slot else -1
            display = self.palette_display(old_color)
            choice = tk.StringVar(value=old_item)
            palette = tk.StringVar(value=display)
            ttk.Combobox(page, textvariable=choice, values=(EMPTY, *items), state='readonly', width=19).grid(row=slot+2, column=1, sticky='ew')
            color_widget = ttk.Combobox(page, textvariable=palette, values=unique((*PALETTE_VALUES, display)), state='readonly', width=15)
            color_widget.grid(row=slot+2, column=2, sticky='ew', padx=(5, 0))
            self.slots[slot] = choice, palette, old_item, display
            self.configure_palette(choice, palette, color_widget)
            choice.trace_add('write', lambda *_args, item=choice, color=palette, widget=color_widget:
                             self.configure_palette(item, color, widget, reset=True))
        self.field('Одежда', 10, 'loadout', tr('ID комплекта в сейве'), character, CAT['loadout_ids'])
        if self.active[0] == 'playerCharacter':
            self.field('Одежда', 11, 'officerUniform', tr('Форма в смене'), self.save.data, CAT['loadout_ids'], kind='profile')
            note = tr('В начале смены игра надевает комплект из поля «Форма в смене».\n«Примерить» заполняет семь редактируемых слотов.')
            self.note('Одежда', 12, note)
        self.note('Одежда', 13, tr('Палитры для предмета стоят в начале списка. При смене вещи редактор подбирает подходящую палитру. «—» означает исходный материал игры.'))

    def configure_palette(self, item, color, widget, reset=False):
        chosen = item.get()
        allowed = palette_options(chosen, CAT) if chosen != EMPTY else ()
        recommended = [self.palette_display(index) for index in allowed]
        if reset:
            if chosen == EMPTY:
                color.set(EMPTY)
            elif color.get() not in recommended:
                color.set(self.palette_display(suggested_palette(chosen, CAT)))
        widget.configure(values=unique((*recommended, *PALETTE_VALUES, color.get())))

    @staticmethod
    def palette_display(index):
        if isinstance(index, int) and 0 <= index < len(CAT['palettes']):
            return PALETTE_VALUES[index + 1]
        return EMPTY if index == -1 or index is None else str(index)

    def apply_outfit(self, name):
        if name not in CAT['loadouts']:
            messagebox.showinfo(tr('Комплект'), tr('Выберите комплект из списка.'), parent=self.root)
            return
        body = self.genes['Body'][0].get()
        for choice, palette, _, _ in self.slots.values():
            choice.set(EMPTY)
            palette.set(EMPTY)
        for spec in CAT['loadouts'][name]:
            if spec.get('bodyTypes') and body not in spec['bodyTypes']:
                continue
            if spec.get('chance', 1) <= 0 or not spec.get('items'):
                continue
            item, _, color = spec['items'][0].partition(':')
            if item in CAT['clothing']:
                info = CAT['clothing'][item]
                choice, palette, _, _ = self.slots[info['slot']]
                choice.set(item)
                if color.isdigit():
                    palette.set(self.palette_display(int(color)))
                else:
                    palette.set(self.palette_display(suggested_palette(item, CAT)))
        self.fields['loadout'][0].set(name)

    def attributes(self, character):
        page = self.pages['Параметры']
        for row, (field, label, values) in enumerate((
            ('level', tr('Уровень'), None), ('experience', tr('Опыт'), None), ('levelUpUnspentPoints', tr('Свободные очки'), None),
            ('weapon', tr('Оружие'), CAT['weapons']), ('weaponAffixes.level', tr('Уровень оружия'), None),
        )):
            self.field('Параметры', row, field, label, character, values)
        ttk.Button(page, text=tr('Способности, состояния, флаги…'), command=self.advanced_lists).grid(row=5, column=0, columnspan=3, sticky='w', pady=8)
        ttk.Label(page, text=tr('Показатели'), style='Heading.TLabel').grid(row=6, column=0, columnspan=3, sticky='w', pady=(8, 4))
        for index, value in enumerate(character.get('moodValues') or []):
            if not isinstance(value, dict):
                continue
            name = value.get('name', '')
            row = index + 7
            ttk.Label(page, text=name).grid(row=row, column=0, sticky='w', pady=4)
            original = str(value.get('value', 0))
            variable = tk.StringVar(value=original)
            ttk.Entry(page, textvariable=variable).grid(row=row, column=1, sticky='ew', pady=4)
            self.moods[index] = variable, original, name

    def contact_page(self, contact):
        if contact is None:
            ttk.Label(self.pages['Контакт'], text=tr('Для этого персонажа отдельной записи контакта нет.')).grid(sticky='w')
            return
        character = self.save.record(self.active)
        relationship = relationship_with_player(character)
        self.field('Контакт', 0, 'playerTrust', tr('Доверие к игроку'), {'playerTrust': float(relationship['value']) if relationship else 0.0})
        self.note('Контакт', 1, tr('Доверие — долгосрочное отношение к игроку, запись You в relationships. Влияет на настроение контакта. Диапазон редактора от −100 до 100.'))
        self.field('Контакт', 2, 'treatment', tr('Недавнее общение'), contact, kind='contact')
        self.note('Контакт', 3, tr('Недавнее общение — модификатор настроения от −40 до 40. Меняется после визитов, ответов и просьб и постепенно затухает после последнего визита.'))
        for row, (path, label) in enumerate((
            ('age', tr('Возраст')), ('job', tr('Профессия')), ('weight', tr('Вес')), ('reason', tr('Код причины поездки')),
            ('pressure', tr('Источник давления')), ('visits', tr('Визиты')), ('lastVisit', tr('Последний визит')),
            ('blocked', tr('Заблокирован')), ('knowsAge', tr('Возраст известен')),
            ('knowsJob', tr('Работа известна')), ('knowsReason', tr('Причина известна')), ('knowsPressure', tr('Давление известно')),
        ), start=4):
            self.field('Контакт', row, path, label, contact, ('false', 'true') if isinstance(contact.get(path), bool) else None, kind='contact')
        self.note('Контакт', 17, tr('Последний визит хранится по внутренним часам игры. −1 означает, что предыдущего визита или причины поездки в записи ещё нет.'))

    def json_page(self, key):
        page = self.pages['JSON']
        path = 'playerCharacter' if key[1] is None else f'phoneBook[{key[1]}]'
        ttk.Label(page, text=tr('Путь в border.json — {0}', path), style='Heading.TLabel', wraplength=420).grid(row=0, column=0, columnspan=3, sticky='w')
        ttk.Button(page, text=tr('Показать и скопировать JSON'), command=lambda: self.json_window(False)).grid(row=1, column=0, columnspan=3, sticky='w', pady=(10, 6))
        ttk.Button(page, text=tr('Редактировать полный JSON…'), command=lambda: self.json_window(True)).grid(row=2, column=0, columnspan=3, sticky='w', pady=4)
        ttk.Label(page, text=tr('В полном JSON доступны отношения, инвентарь, экипировка и остальные поля записи.'),
                  style='Muted.TLabel', wraplength=420).grid(row=3, column=0, columnspan=3, sticky='w', pady=8)
        if self.save.contact(key)[1] is not None:
            ttk.Button(page, text=tr('Показать JSON контакта'), command=self.contact_json).grid(row=4, column=0, columnspan=3, sticky='w')

    @staticmethod
    def parse(value, old, field, label):
        if isinstance(old, bool):
            if value not in ('true', 'false'):
                raise ValueError(tr('«{0}» принимает true или false.', label))
            return value == 'true'
        if isinstance(old, int) or field in ('level', 'experience', 'levelUpUnspentPoints', 'weaponAffixes.level'):
            try:
                number = int(value)
            except ValueError:
                raise ValueError(tr('«{0}» принимает целое число.', label)) from None
            if not -2147483648 <= number <= 2147483647 or field == 'level' and number < 1:
                raise ValueError(tr('Число в поле «{0}» вне диапазона.', label))
            return number
        if isinstance(old, float) or field in ('voicePitch', 'appearance.size', 'appearance.faceEmission', 'detailedData.height', 'detailedData.weight'):
            try:
                number = float(value.replace(',', '.'))
            except ValueError:
                raise ValueError(tr('«{0}» принимает число.', label)) from None
            if not math.isfinite(number) or abs(number) > 3.4028234e38:
                raise ValueError(tr('Число в поле «{0}» вне диапазона.', label))
            return number
        if field in ('name', 'lastName') and len(value) > 40:
            raise ValueError(tr('«{0}» принимает до 40 символов.', label))
        return None if field in NULLABLE and not value else value

    def collect_form(self, preview=False):
        character = deepcopy(self.save.record(self.active))
        contact = None if preview else deepcopy(self.save.contact(self.active)[1])
        uniform = None
        for field, (var, old, previous, label) in self.fields.items():
            if var.get() == previous or (preview and field != 'race' and not field.startswith('appearance.')):
                continue
            value = var.get().strip()
            if field == 'officerUniform':
                if value not in CAT['loadout_ids']:
                    raise ValueError(tr('Выберите известный игровой комплект для формы в смене.'))
                uniform = value
                continue
            if field == 'playerTrust':
                trust = self.parse(value, 0.0, field, label)
                if not -100 <= trust <= 100:
                    raise ValueError(tr('Укажите доверие от −100 до 100.'))
                set_player_trust(character, trust)
                continue
            target = character
            if field.startswith('contact.'):
                target, field = contact, field.removeprefix('contact.')
            if field in ('race', 'personality'):
                options = CAT['racial'] if field == 'race' else CAT['personalities']
                if value not in options:
                    raise ValueError(tr('Выберите значение поля «{0}» из списка.', label))
                replace_status(character, old, value, options)
            parsed = self.parse(value, 0.0 if field == 'treatment' and target is contact else old, field, label)
            if field == 'treatment' and target is contact and not -40 <= parsed <= 40:
                raise ValueError(tr('Укажите модификатор общения от −40 до 40.'))
            set_at(target, field, parsed)
        edits = {group: '' if var.get() == EMPTY else var.get()
                 for group, (var, original, _) in self.genes.items() if var.get() != original}
        if edits:
            replace_genes(character, edits, CAT['genes'])
        wardrobe = {}
        for slot, (item, color, old_item, old_color) in self.slots.items():
            if (item.get(), color.get()) == (old_item, old_color):
                continue
            palette = -1 if color.get() == EMPTY else int(color.get().split(' · ', 1)[0])
            wardrobe[slot] = ('' if item.get() == EMPTY else item.get(), palette)
        if wardrobe:
            change_outfit(character['appearance'], wardrobe, CAT['clothing'])
        if not preview:
            for index, (var, original, label) in self.moods.items():
                if var.get() != original:
                    character['moodValues'][index]['value'] = self.parse(var.get(), 0.0, '', label)
        return character, contact, uniform

    def commit(self):
        if self.active is None:
            return False
        source = self.save.record(self.active)
        old_contact = self.save.contact(self.active)[1]
        try:
            character, contact, uniform = self.collect_form()
            if character != source or contact != old_contact:
                self.save.update(self.active, character, contact)
            if uniform is not None:
                self.save.data['officerUniform'] = uniform
        except (ValueError, TypeError, KeyError) as exc:
            messagebox.showerror(tr('Проверьте параметры'), str(exc), parent=self.root)
            return False
        self.title.configure(text=label_for(character))
        for field, (var, _, _, label) in self.fields.items():
            if field == 'officerUniform':
                old = self.save.data.get(field)
            elif field == 'playerTrust':
                relationship = relationship_with_player(character)
                old = relationship['value'] if relationship else 0.0
            elif field.startswith('contact.'):
                old = get_at(contact, field.removeprefix('contact.'))
            else:
                old = get_at(character, field)
            self.fields[field] = var, old, var.get(), label
        for group, (var, _, widget) in self.genes.items():
            self.genes[group] = var, var.get(), widget
        for slot, (item, color, _, _) in self.slots.items():
            self.slots[slot] = item, color, item.get(), color.get()
        for index, (var, _, label) in self.moods.items():
            self.moods[index] = var, var.get(), label
        return True

    def reset(self):
        if self.active is None or not messagebox.askyesno(tr('Сбросить изменения'), tr('Вернуть исходные значения персонажа?'), parent=self.root):
            return
        field, index = self.active
        draft = self.save.drafts.get(self.save.record(self.active)['id'])
        if index is None:
            for key in ('playerCharacter', 'officerCustom', 'officerPending', 'officerUniform'):
                if key in self.save.baseline:
                    self.save.data[key] = deepcopy(self.save.baseline[key])
        else:
            contact_index, _ = self.save.contact(self.active)
            if draft:
                self.save.update(self.active, *deepcopy(draft))
            else:
                self.save.data[field][index] = deepcopy(self.save.baseline[field][index])
                if contact_index is not None:
                    self.save.data['contacts'][contact_index] = deepcopy(self.save.baseline['contacts'][contact_index])
        self.show_record(self.active)
        self.status.configure(text=tr('Значения персонажа восстановлены.'))

    def text_window(self, title, caption, value, apply=None, choices=None):
        window = tk.Toplevel(self.root, background=BG)
        window.title(title)
        window.geometry('790x580')
        window.transient(self.root)
        window.grab_set()
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text=caption, wraplength=735).pack(anchor='w', pady=(0, 8))
        area = ttk.Frame(frame)
        area.pack(fill='both', expand=True)
        scroll = ttk.Scrollbar(area)
        text = tk.Text(area, undo=bool(apply), wrap='none', background=INSET, foreground=INK,
                       insertbackground=INK, selectbackground='#416055', font=('Consolas', 10), yscrollcommand=scroll.set)
        scroll.configure(command=text.yview)
        scroll.pack(side='right', fill='y')
        text.pack(fill='both', expand=True)
        text.insert('1.0', value)
        if not apply:
            text.configure(state='disabled')
        actions = ttk.Frame(frame)
        actions.pack(fill='x', pady=(8, 0))
        if choices:
            current = tk.StringVar()
            ttk.Combobox(actions, textvariable=current, values=choices, width=28).pack(side='left')
            ttk.Button(actions, text=tr('Добавить'), command=lambda: text.insert('end-1c', '\n' + current.get()) if current.get() in choices else None).pack(side='left', padx=4)

        def clipboard():
            self.root.clipboard_clear()
            self.root.clipboard_append(text.get('1.0', 'end-1c'))
            window.title(title + tr(' · Скопировано'))

        def use():
            try:
                apply(text.get('1.0', 'end-1c'))
            except (ValueError, TypeError, KeyError) as exc:
                messagebox.showerror(tr('Проверьте данные'), str(exc), parent=window)
            else:
                window.destroy()

        ttk.Button(actions, text=tr('Закрыть'), command=window.destroy).pack(side='right')
        if apply:
            ttk.Button(actions, text=tr('Применить'), style='Accent.TButton', command=use).pack(side='right', padx=5)
        ttk.Button(actions, text=tr('Скопировать'), command=clipboard).pack(side='right', padx=5)

    def json_window(self, editable):
        if not self.commit():
            return
        key = self.active
        character = self.save.record(key)
        _, contact = self.save.contact(key)
        path = 'playerCharacter' if key[1] is None else f'phoneBook[{key[1]}]'

        def apply(value):
            updated = read_json(value)
            if not isinstance(updated, dict):
                raise ValueError(tr('Вставьте объект JSON.'))
            self.save.update(key, updated.get('character'), updated.get('contact'))
            self.show_record(key)

        if editable:
            value = {'character': character}
            if contact is not None:
                value['contact'] = contact
            self.text_window(tr('Полная запись'), tr('character — персонаж, contact — связанная запись телефона.'), encode(value), apply)
        else:
            caption = (tr('Добавьте объект в массив phoneBook. Затем добавьте связанный объект из «JSON контакта» в contacts.')
                       if character['id'] in self.save.drafts else tr('Замените объект {0} в border.json. ID — {1}.', path, character["id"]))
            self.text_window(tr('JSON персонажа'), caption, encode(character))

    def contact_json(self):
        if self.commit():
            index, contact = self.save.contact(self.active)
            caption = (tr('Добавьте объект в массив contacts.') if contact['id'] in self.save.drafts
                       else tr('Замените объект contacts[{0}]. ID — {1}.', index, contact["id"]))
            self.text_window(tr('JSON контакта'), caption, encode(contact))

    def advanced_lists(self):
        if not self.commit():
            return
        character = self.save.record(self.active)
        window = tk.Toplevel(self.root, background=BG)
        window.title(tr('Параметры списков'))
        window.geometry('335x235')
        window.transient(self.root)
        window.grab_set()
        condition_ids = sorted({item for items in CAT['conditions'].values() for item in items})
        known_flags = sorted({flag for _, record in self.save.records() for flag in (record.get('flags') or [])
                              if isinstance(flag, str) and not flag.startswith('trackstat_')})
        flag_help = (tr('Обычно это поле оставляют пустым. Флаги хранит сама игра, например origin_* задаёт происхождение, stat_* хранит счётчик, а trackstat_* может содержать ID другого персонажа. Список под полем ввода берётся из этого сейва. Добавляйте по одному известному флагу на строку.'))

        def edit(path, label, available):
            window.destroy()

            def apply(value):
                updated = deepcopy(character)
                set_at(updated, path, [item.strip() for item in value.splitlines() if item.strip()])
                self.save.update(self.active, updated)
                self.show_record(self.active)

            self.text_window(tr(label), tr(flag_help if path == 'flags' else 'По одному игровому идентификатору на строку.'),
                             '\n'.join(get_at(character, path) or []), apply, available)

        for path, label, values in (
            ('learnedAbilities', tr('Способности'), CAT['abilities']), ('statusEffects', tr('Гены и другие состояния'), condition_ids),
            ('flags', tr('Флаги'), known_flags), ('weaponAffixes.affixes', tr('Модификаторы оружия'), CAT['affixes']),
            ('interests.interests', tr('Интересы'), CAT['items']),
        ):
            ttk.Button(window, text=tr(label), command=lambda p=path, n=label, v=values: edit(p, n, v)).pack(fill='x', padx=12, pady=(6, 0))

    def write(self, copy=False):
        if not self.commit():
            return
        destination = self.save.path
        if copy:
            destination = filedialog.asksaveasfilename(title=tr('Сохранить копию'), defaultextension='.json',
                                                        initialdir=self.save.path.parent, initialfile='border-edited.json',
                                                        filetypes=[('JSON', '*.json')])
            if not destination:
                return
        elif not self.save.changed:
            self.status.configure(text=tr('Изменений для записи нет.'))
            return
        elif not messagebox.askyesno(tr('Записать в сейв'), tr('Закройте игру перед записью. Записать изменения и создать резервную копию?'), parent=self.root):
            return
        baseline = {record['id']: record for record in [self.save.baseline.get('playerCharacter'), *(self.save.baseline.get('phoneBook') or [])]
                    if isinstance(record, dict) and 'id' in record}
        problems = []
        for _, record in self.save.records():
            before = baseline.get(record['id'])
            if record == before:
                continue
            previous = compatibility(before, CAT) if before else {}
            problems.extend(f'{label_for(record)} — {message}' for key, message in compatibility(record, CAT).items()
                            if key not in previous and not (isinstance(key, tuple) and key[0] == 'face'))
        if problems:
            summary = '\n'.join(problems[:8])
            if len(problems) > 8:
                summary += '\n…'
            if not messagebox.askyesno(tr('Проверка совместимости'), tr('Новые замечания перед записью:\n\n{0}\n\nВсё равно записать?', summary), parent=self.root):
                return
        try:
            backup = self.save.write(destination, CAT)
        except (OSError, ValueError) as exc:
            messagebox.showerror(tr('Запись сохранения'), str(exc), parent=self.root)
            return
        self.show_record(self.active)
        self.status.configure(text=tr('Записано: {0}', Path(destination).name) + (tr('  ·  Резервная копия: {0}', backup.name) if backup else ''))

    def allow_discard(self):
        if self.active is not None and not self.commit():
            return messagebox.askyesno(tr('Закрыть без записи'), tr('Сбросить правки с ошибками?'), parent=self.root)
        return not self.save.changed or messagebox.askyesno(tr('Закрыть без записи'), tr('Есть изменения в редакторе. Отбросить их?'), parent=self.root)

    def center_preview(self, event):
        center = (event.width / 2, event.height / 2)
        self.image.coords(self.image_item, *center)
        self.image.coords(self.image_text, *center)

    def begin_drag(self, event):
        self.drag_x = event.x

    def rotate_drag(self, event):
        if self.drag_x is not None:
            self.rotate((event.x - self.drag_x) * 0.65)
        self.drag_x = event.x

    def rotate(self, delta):
        self.yaw = (self.yaw + delta + 180) % 360 - 180

    def zoom_preview(self, event):
        self.zoom = min(2.5, max(0.55, self.zoom * 1.12 ** (event.delta / 120)))
        return 'break'

    def toggle_preview(self):
        if self.preview is not None:
            self.stop_preview()
            return
        if self.active is None:
            self.preview_status.configure(text=tr('Откройте сейв и выберите персонажа.'))
            return
        if not self.game:
            game = filedialog.askdirectory(title=tr('Папка с Border Keeper.exe'))
            if not game or not (Path(game) / 'Border Keeper.exe').is_file():
                self.preview_status.configure(text=tr('Укажите папку с Border Keeper.exe.'))
                return
            self.game = Path(game)
        preview = self.preview = Preview(self.game, HERE)
        cancel = self.preview_cancel = threading.Event()
        result = queue.Queue()
        self.preview_button.configure(text=tr('Остановить 3D'))
        self.image.itemconfigure(self.image_text, text=tr('Запуск Unity…'))
        self.preview_status.configure(text=tr('При первом запуске подготовка может занять несколько минут.'))

        def launch():
            try:
                preview.launch()
                result.put(None)
                if cancel.is_set():
                    preview.close()
            except Exception as exc:
                result.put(str(exc))

        def ready():
            try:
                error = result.get_nowait()
            except queue.Empty:
                self.root.after(100, ready)
                return
            if self.preview is not preview:
                return
            self.preview_cancel = None
            if cancel.is_set() or error:
                self.stop_preview(error or tr('Запуск остановлен.'))
                return
            self.preview_button.state(['!disabled'])
            self.preview_model = self.preview_view = None
            self.preview_shown = self.preview_sequence = 0
            self.send_look()
            self.preview_tick(preview)

        threading.Thread(target=launch).start()
        self.root.after(100, ready)

    def queue_preview(self, *_):
        if self.preview is None or self.preview_cancel is not None:
            return
        if self.preview_debounce is not None:
            self.root.after_cancel(self.preview_debounce)
        self.preview_debounce = self.root.after(230, self.send_look)

    def send_look(self):
        self.preview_debounce = None
        if self.preview is None or self.active is None:
            return
        try:
            character, _, _ = self.collect_form(preview=True)
        except (ValueError, KeyError, TypeError) as exc:
            self.preview_status.configure(text=str(exc))
            return
        current = outfit_items(character['appearance'].get('clothing'), CAT['clothing'])
        colors = character['appearance'].get('clothingPalettes') or []
        corrected = {}
        for slot, item in current.items():
            palette = colors[slot] if len(colors) > slot else -1
            if not isinstance(palette, int) or not 0 <= palette < len(CAT['palettes']):
                corrected[slot] = (item, suggested_palette(item, CAT))
        if corrected:
            change_outfit(character['appearance'], corrected, CAT['clothing'])
        model = tuple(character.get(name) for name in ('id', 'race', 'statusEffects', 'appearance'))
        self.preview_hint = (tr('Мышь — поворот · Колесо — масштаб')
                             + (tr('\nПри отсутствии палитры показан подходящий цвет.') if corrected else ''))
        if model == self.preview_model:
            return
        next_revision = self.preview_sequence + 1
        try:
            self.preview.send('look', {'character': character, 'revision': next_revision})
        except PermissionError:
            self.queue_preview()
            return
        except (OSError, ValueError) as exc:
            self.preview_status.configure(text=str(exc))
            return
        self.preview_model = model
        self.preview_sequence = next_revision
        self.preview_deadline = time.monotonic() + (120 if not self.preview_shown else 20)
        self.preview_status.configure(text=tr('Unity обновляет модель…'))

    def preview_tick(self, preview):
        if self.preview is not preview:
            return
        if preview.process.poll() is not None:
            self.stop_preview(tr('Unity завершила работу. Журнал — ') + str(preview.session / 'unity.log'))
            return
        pose = next((value for name, value in POSES.items() if tr(name) == self.pose.get()), 'Idle')
        face = next((value for name, value in FACES.items() if tr(name) == self.face.get()), 'Normal')
        view = (round(self.yaw, 2), round(self.zoom, 3), self.shot.get() == tr('Весь рост'), pose, face)
        if view != self.preview_view:
            try:
                preview.send('view', dict(zip(('yaw', 'zoom', 'full', 'pose', 'face'), view)))
                self.preview_view = view
            except PermissionError:
                pass
            except OSError as exc:
                self.stop_preview(str(exc))
                return
        frame = preview.frame()
        if frame:
            width, height, revision, pixels = frame
            if revision >= self.preview_sequence:
                self.paint_frame(width, height, pixels)
                if self.preview_shown != revision:
                    self.preview_shown = revision
                    self.preview_status.configure(text=self.preview_hint)
        if self.preview_shown < self.preview_sequence:
            error_path = preview.session / 'error.txt'
            if error_path.exists() and not (preview.session / 'look.json').exists():
                try:
                    error = error_path.read_text(encoding='utf-8-sig', errors='replace').splitlines()[0]
                except (OSError, IndexError):
                    error = ''
                if error:
                    self.preview_status.configure(text=error)
            elif time.monotonic() > self.preview_deadline:
                self.stop_preview(tr('Unity не завершила загрузку модели. Журнал — ') + str(preview.session / 'unity.log'))
                return
        self.root.after(33, lambda: self.preview_tick(preview))

    def stop_preview(self, text=tr('Модель и материалы игры')):
        if self.preview_cancel is not None:
            self.preview_cancel.set()
            self.preview_button.state(['disabled'])
            self.preview_status.configure(text=tr('Остановка запуска…'))
            return
        preview, self.preview = self.preview, None
        if self.preview_debounce is not None:
            self.root.after_cancel(self.preview_debounce)
            self.preview_debounce = None
        if preview is not None:
            preview.close()
        self.photo = None
        self.image.itemconfigure(self.image_item, image='')
        self.image.itemconfigure(self.image_text, text=tr('Включите 3D для предпросмотра'))
        self.preview_button.configure(text=tr('Включить 3D'))
        self.preview_button.state(['!disabled'])
        self.preview_status.configure(text=text)

    def paint_frame(self, width, height, pixels):
        box = max(180, self.image.winfo_width() - 6), max(180, self.image.winfo_height() - 6)
        try:
            from PIL import Image, ImageTk
        except ImportError:
            stride = width * 4
            upside_down = b''.join(pixels[i:i+stride] for i in range(len(pixels)-stride, -1, -stride))
            rgb = bytearray(width * height * 3)
            rgb[0::3], rgb[1::3], rgb[2::3] = upside_down[0::4], upside_down[1::4], upside_down[2::4]
            ppm = f'P6\n{width} {height}\n255\n'.encode() + rgb
            scale = max(1, math.ceil(max(width / box[0], height / box[1])))
            self.photo = tk.PhotoImage(data=ppm, format='PPM').subsample(scale)
        else:
            picture = Image.frombytes('RGBA', (width, height), pixels, 'raw', 'RGBA', 0, -1).convert('RGB')
            picture.thumbnail(box, Image.Resampling.BILINEAR)
            if self.photo is not None and (self.photo.width(), self.photo.height()) == picture.size:
                self.photo.paste(picture)
                return
            self.photo = ImageTk.PhotoImage(picture)
        self.image.itemconfigure(self.image_item, image=self.photo)
        self.image.itemconfigure(self.image_text, text='')

    def close(self):
        if self.save and not self.allow_discard():
            return
        if self.preview_cancel is not None:
            self.preview_cancel.set()
            if self.preview.process is not None:
                self.preview.close()
        else:
            self.stop_preview()
        self.root.destroy()


if __name__ == '__main__':
    if FROZEN:
        # Unity and the C# compiler need the normal Windows DLL search path.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    root = tk.Tk()
    Editor(root)
    root.mainloop()
