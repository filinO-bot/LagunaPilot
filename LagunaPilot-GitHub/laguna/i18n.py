# SPDX-License-Identifier: GPL-3.0-only
"""Interface language. Source strings are English; Russian is looked up at display time.

T(text) returns the text unchanged in English. In Russian it matches exact strings, then
f-string templates (placeholders become wildcards and are translated in turn), then known
prefixes/suffixes and " · " separated parts. Unknown text is left as is, never an error.
"""
import re

LANGS=('en','ru')
LANG='en'

RU={
    'Restart requires the game window':'Перезапуск доступен только в окне игры',
    'Restart window changed or covered':'Окно перезапуска изменилось или перекрыто',
    'Restart button changed':'Кнопка перезапуска изменилась',
    'Cursor moved during restart':'Курсор сместился при перезапуске',
    'Play or Octo coin balance not confirmed':'Не подтверждены «Играть» и запас Окто-монеток',
    'new round not confirmed, no second click':'новая партия не подтверждена, повторного нажатия не было',
    'waiting for game over':'жду экран поражения',
    'Switch to the game within 6 seconds and keep it in focus. Hold F8 to stop.':'Перейдите в игру за 6 секунд и оставьте её активной. Для остановки удерживайте F8.',
    'Restart after defeat':'После поражения играть снова',
    ' coins':' мон.',
    'Windows, Russian game only. No boosters. Each new round uses one Octo coin. Set the maximum on the right.':'Только Windows, русская игра. Без усилителей. Каждый старт расходует одну Окто-монетку. Справа задайте максимум.',
    'Game over':'Поражение',
    'round ended':'игра закончена',
    'limit reached':'лимит достигнут',
    'New rounds {n}':'Новых партий {n}',
    'Total moves {n}':'Всего ходов {n}',
    'Images':'Изображения',
    'Interface language':'Язык интерфейса',
    'Rewards OK {n}':'Награды ОК {n}',
    'Recoveries {n}':'Восстановлений {n}',
    'not all counted':'не все учтены',
    '   •   Locked':'   •   Заблокированы',
    '   •   Shells up to 58,000':'   •   Ракушки до 58 000',
    '  /  Recoveries {recoveries}':'  /  Восстановлений {recoveries}',
    '  /  Rewards OK {self.receipts}':'  /  Награды ОК {self.receipts}',
    'Accept a board the model did not predict when both score counters rose by the same amount':'Принимать поле, которое модель не предсказала, если оба счётчика выросли на одну и ту же величину',
    'Autopilot':'Автопилот',
    'Autopilot running   ·   F8 to stop':'Автопилот работает   ·   F8 для остановки',
    'BOARD STATE':'СОСТОЯНИЕ ПОЛЯ',
    'Block':'Блок',
    'Blurry preview strip':'Нечёткая полоса предпросмотра',
    'Board changed before the move':'Поле изменилось до хода',
    'Board changed while selecting the shell. Check the selection manually':'Поле изменилось при выборе ракушки. Проверьте выбор вручную',
    'Board frame not found or two boards visible':'Рамка поля не найдена или видны два поля',
    'Board is covered by another window':'Поле перекрыто другим окном',
    'Board is still moving or mechanics do not match':'Поле ещё движется или механика не совпадает',
    'Board, score or stock changed before the shell was used':'Поле, счёт или запас изменились до расхода ракушки',
    'CONTROLS':'УПРАВЛЕНИЕ',
    'Cannot confirm the shell use':'Нельзя подтвердить расход ракушки',
    'Cannot read file {path}':'Ошибка чтения файла {path}',
    'Cannot see the Laguna Rosa tab or its title changed':'Не вижу вкладку Laguna Rosa или изменился её заголовок',
    'Check colors and geometry':'Проверьте цвета и геометрию',
    'Check the board borders and the visibility of the bottom strip':'Проверьте границы поля и видимость нижней полосы',
    'Check the layout':'Проверьте разметку',
    'Choose a different file':'Выберите другой файл',
    'Continue after unexpected cascades':'Продолжать после неожиданных каскадов',
    'Could not capture the frame (window off-screen?)':'Не удалось захватить кадр (окно за пределами экрана?)',
    'Could not confirm the board · {cause}':'Не удалось подтвердить поле · {cause}',
    'Could not verify the game name':'Не удалось проверить имя игры',
    'Could not verify the shell stock':'Не удалось проверить запас ракушек',
    'Cursor is restricted':'Курсор ограничен',
    'Cursor moved before pressing OK':'Курсор сместился перед нажатием ОК',
    'Cursor moved before using the shell':'Курсор сместился перед применением ракушки',
    'Database copy':'Копия базы',
    'Demo   ·   Control disabled':'Демонстрация   ·   Управление выключено',
    'Done   ·   ':'Готово   ·   ',
    'Edit applies only to analysis of this frame':'Правка действует только для анализа этого кадра',
    'Edit frame':'Правка кадра',
    'Edit layout':'Правка разметки',
    'Export CSV':'Экспорт CSV',
    'Export JSON':'Экспорт JSON',
    'FILE   /   ':'ФАЙЛ   /   ',
    'File for analysis   ·   Control disabled':'Файл для анализа   ·   Управление выключено',
    'Focus, position or window size changed':'Изменились фокус, положение или размер окна',
    'Forecast allowed for search':'Прогноз допущен к поиску',
    'Frame size changed':'Изменился размер кадра',
    'Frame x, y, width, height in pixels. Blocks [row, column, length, color], zero-based.':'Рамка x, y, ширина, высота в пикселях. Блоки [ряд, столбец, длина, цвет] с нуля.',
    'Game version, if known':'Версия игры, если известна',
    'Green':'Зелёный',
    'Headroom   {vals["headroom"]} rows      Moves   {vals["mobility"]}':'Запас высоты   {vals["headroom"]} ряд.      Сдвигов   {vals["mobility"]}',
    'I understand the Steam account ban risk':'Понимаю риск блокировки аккаунта в Steam',
    'I understand the account ban risk':'Понимаю риск блокировки аккаунта',
    'Images (*.png *.jpg *.jpeg *.bmp)':'Изображения (*.png *.jpg *.jpeg *.bmp)',
    'Import records':'Импорт записей',
    'Import watch':'Импорт watch',
    'Interrupted':'Прервано',
    'Invalid limit':'Недопустимый лимит',
    'Items    ':'Предметы    ',
    'Laguna Pilot • Octopus Invasion':'Laguna Pilot • Нашествие осьминожек',
    'Laguna Rosa tab in browser':'Вкладка Laguna Rosa в браузере',
    'LagunaRosa.exe window':'Окно LagunaRosa.exe',
    "Limit reached · Moves {n}  /  Waves {wave if continuous else 'not all counted'}":"Лимит достигнут · Ходы {n}  /  Волны {wave if continuous else 'не все учтены'}",
    'Log and waves':'Журнал и волны',
    'Long pause before the move':'Долгая пауза перед ходом',
    'Long pause. Start a new recording':'Длинная пауза. Начните новую запись',
    "Long-wave rate after a similar wave    {label_risk}     •     Phase changes    {len(phases['change_points'])}":"Частота длинных волн после похожей волны    {label_risk}     •     Смены фазы    {len(phases['change_points'])}",
    'MANUAL CHECK':'РУЧНАЯ ПРОВЕРКА',
    'MOVE OPTIONS   /   MODEL UNVERIFIED':'ВАРИАНТЫ ХОДА   /   МОДЕЛЬ НЕ ПРОВЕРЕНА',
    'Missed observations. Session aborted':'Пропуск наблюдений. Сеанс прерван',
    'Mode':'Режим',
    'Movable blocks    ×1   {vals["singles"]}      ×2   {vals["doubles"]}':'Подвижные блоки    ×1   {vals["singles"]}      ×2   {vals["doubles"]}',
    'Move limit':'Лимит ходов',
    'Move not confirmed by the model. Discrepancy recorded':'Ход не подтверждён моделью. Записано расхождение',
    'Moves':'Ходы',
    'No X11 connection. An X11 session is required (on Wayland: Xorg or XWayland with DISPLAY)':'Нет подключения к X11. Нужен сеанс X11 (в Wayland: Xorg или XWayland с DISPLAY)',
    'No active window':'Нет активного окна',
    'No blocks or preview':'Нет блоков или предпросмотра',
    'No limit':'Без лимита',
    'No safe move. Check the score, the stock and whether splitting is possible':'Нет безопасного сдвига. Проверьте счёт, запас и возможность разделения',
    'No safe shift found within the search range':'Не найден безопасный сдвиг в пределах поиска',
    'No suitable move':'Подходящего хода нет',
    'No visible blocks':'Нет видимых блоков',
    'No window coordinates':'Нет координат окна',
    'OCTOPUS INVASION     /     0.10.0':'НАШЕСТВИЕ ОСЬМИНОЖЕК     /     0.10.0',
    'Observation':'Наблюдение',
    'Observe':'Наблюдать',
    'Observing':'Идёт наблюдение',
    'Only when there is no safe move. Golden shell first, then turquoise if golden does not fit. At most one until the next move. The music box is not used.':'Только при отсутствии безопасного сдвига. Сначала золотая, затем бирюзовая, если золотая не подходит. Не более одной до следующего хода. Шкатулка не используется.',
    'Open a round already in progress. The window minimizes while running. You have 6 seconds to switch to the game.':'Откройте начатую партию. После запуска окно свернётся на время работы. У вас будет 6 секунд для переключения в игру.',
    'Open frame':'Открыть кадр',
    'Open screenshot':'Открыть снимок',
    'Open the game board within {n} s   ·   F8 to cancel':'Откройте поле игры за {n} с   ·   F8 для отмены',
    'Open the game within 6 seconds. Stop with F8.':'Откройте игру за 6 секунд. Остановка F8.',
    'Orange':'Оранжевый',
    'Period not confirmed. Series with gaps are excluded from independent validation.':'Период не подтверждён. Серии с пропусками исключены из независимой проверки.',
    'Pink':'Розовый',
    'Press “OK” after a shell reward':'Нажимать «Ок» после награды за ракушку',
    'Preview missing or completely filled':'Предпросмотр отсутствует или полностью заполнен',
    "Previews  {len(fc['levels'])}     •     Candidate period  {fc['period'] or '—'}     •     95% CI  {band}":"Предпросмотров  {len(fc['levels'])}     •     Период-кандидат  {fc['period'] or '—'}     •     95% ДИ  {band}",
    'Purple':'Фиолетовый',
    'Records will appear here after the first observation or autopilot run.':'Здесь появятся записи после первого запуска наблюдения или автопилота.',
    'Release keys and mouse buttons':'Отпустите клавиши и кнопки мыши',
    'Result':'Завершение',
    'Reward button is covered':'Кнопка награды перекрыта',
    'Reward window size changed':'Размер окна награды изменился',
    'Round':'Партия',
    'Round   {score(f.score)}      Total   {score(f.total)}      Blocks   {len(f.blocks)}':'Раунд   {score(f.score)}      Общий   {score(f.total)}      Блоков   {len(f.blocks)}',
    'Run longer than 4 in row {r+1}':'Скопление длиннее 4 в ряду {r+1}',
    'SAMPLE':'ПРИМЕР',
    'SESSION  {s[:8]}     /     MOVES  {n}     WAVES  {w if w is not None else "—"}':'СЕАНС  {s[:8]}     /     ХОДЫ  {n}     ВОЛНЫ  {w if w is not None else "—"}',
    'SHARE OF CELLS IN 3–4 BLOCKS   /   LAST 80 PREVIEWS':'ДОЛЯ КЛЕТОК В БЛОКАХ 3–4   /   ПОСЛЕДНИЕ 80 ПРЕДПРОСМОТРОВ',
    'Save':'Сохранить',
    'Save board locally • 7 days, up to 1 GiB':'Сохранять поле локально • 7 дней, до 1 ГиБ',
    'Select a record':'Выберите запись',
    'Shell':'Ракушка',
    'Shell target is covered':'Цель ракушки перекрыта',
    'Shell use not confirmed. It was not pressed again':'Нет подтверждения расхода ракушки. Повторного нажатия не было',
    'Spend shells when stuck, up to 58,000 points':'Тратить ракушки в тупике до 58 000 очков',
    'Start':'Начало',
    'Start autopilot':'Запустить автопилот',
    'Stop   F8':'Стоп   F8',
    'Stopped by user':'Остановлено пользователем',
    'The X server has no XTEST extension':'У сервера X нет расширения XTEST',
    'Top border is occupied':'Верхняя граница занята',
    'Unclear border {r+1} × {end}':'Неясная граница {r+1} × {end}',
    'Unclear cell':'Неясная клетка',
    'Unclear cell {r+1} × {c+1}':'Неясная клетка {r+1} × {c+1}',
    'Unsupported X11 screen format':'Неподдерживаемый формат экрана X11',
    'Until F8, end of round or a board check error':'До F8, окончания партии или ошибки проверки поля',
    'Waited {now-start:.1f} s · {cause}. Move was not repeated':'Ожидание {now-start:.1f} с · {cause}. Ход не повторялся',
    'Watch import':'Импорт watch',
    'Wave numbers not confirmed':'Номера волн не подтверждены',
    'Waves':'Волны',
    'Window does not match the selected mode':'Окно не соответствует выбранному режиму',
    'Window is minimized':'Окно свёрнуто',
    'Windows rejected the mouse input':'Windows отклонила ввод мышью',
    'board did not change':'поле не изменилось',
    'board did not return after OK':'после ОК поле не вернулось',
    'board re-verified':'поле проверено заново',
    'board stable after cascade':'поле устойчиво после каскада',
    'checking new board fill':'проверяю новое заполнение поля',
    'frame did not return':'рамка не вернулась',
    'frame shifted':'рамка смещена',
    'initial board not recognized':'начальное поле не распознано',
    'not enough checks':'недостаточно проверок',
    'not enough data':'мало данных',
    'result did not match the calculation':'результат не совпал с расчётом',
    'rows still falling or full':'ряды ещё падают или заполнены',
    'shell effect not confirmed':'эффект ракушки не подтверждён',
    'waiting for cascade to end':'ожидание окончания каскада',
    '{color} × {b.w}   {arrow}   {abs(move.x-b.x)} cells   ·   row {b.y+1}, column {b.x+1}':'{color} × {b.w}   {arrow}   {abs(move.x-b.x)} кл.   ·   ряд {b.y+1}, столбец {b.x+1}',
}

def set_lang(code):
    global LANG
    LANG=code if code in LANGS else 'en'

def get_lang():
    return LANG

_PH=re.compile(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}')
_templates=[]
for _k,_v in RU.items():
    if _PH.search(_k):
        _ex=_PH.findall(_k)
        _parts=_PH.split(_k)
        _rx=re.compile(''.join(re.escape(p)+('(.+?)' if i<len(_ex) else '') for i,p in enumerate(_parts)),re.S)
        _slots=[]
        _vex=_PH.findall(_v)
        for _i,_e in enumerate(_vex):
            _slots.append(_ex.index(_e) if _e in _ex else (_i if len(_vex)==len(_ex) else None))
        _templates.append((len(_k)-sum(map(len,_ex)),_rx,_PH.split(_v),_slots))
_templates.sort(key=lambda t:-t[0])
_plain=sorted((k for k in RU if not _PH.search(k) and len(k)>=5),key=len,reverse=True)

def _line(s):
    if not s.strip():
        return s
    if s in RU and not _PH.search(s):
        return RU[s]
    for _,rx,parts,slots in _templates:
        m=rx.fullmatch(s)
        if m:
            out=[parts[0]]
            for i,slot in enumerate(slots):
                out.append(_line(m.group(slot+1)) if slot is not None else '')
                out.append(parts[i+1])
            return ''.join(out)
    for sep in (' · ','  /  '):
        if sep in s:
            return sep.join(_line(p) for p in s.split(sep))
    for k in _plain:
        if s.startswith(k) and s!=k:
            return RU[k]+_line(s[len(k):])
        if s.endswith(k) and s!=k:
            return _line(s[:-len(k)])+RU[k]
    return s

def T(text):
    if LANG!='ru' or not isinstance(text,str) or not text:
        return text
    return '\n'.join(_line(l) for l in text.split('\n'))
