"""Versions settings shared by both Kodi settings layouts."""

from kodi_six import xbmcgui
from plexnet import plexapp
from lib.i18n import T
from lib import util, version_ranking as ranking
from . import dialog, kodigui


HOME_AREAS = ('master', 'home', 'continue')


def active_server():
    return getattr(plexapp.SERVERMANAGER, 'selectedServer', None)


class Toggle:
    type = 'BOOL'
    userAware = True
    desc = ''
    default = True

    def __init__(self, name, label, group):
        self.ID = 'versions_' + name
        self.name = name
        self.label = label
        self.group = group
        self.default = group != 'inferred'

    def should_show(self):
        return True

    def get(self):
        prefs = ranking.read(active_server())
        if self.group == 'inferred':
            return bool(prefs.get('inferred'))
        return self.name not in prefs.get(self.group, [])

    def set(self, value):
        server = active_server()
        prefs = ranking.read(server)
        if self.group == 'inferred':
            prefs['inferred'] = value
        else:
            old = prefs.get(self.group, [])
            prefs[self.group] = [k for k in old if k != self.name] + ([] if value else [self.name])
        changed = self.group == 'ungrouped' and self.get() != bool(value)
        ranking.save(server, prefs)
        if changed and self.name in HOME_AREAS:
            # Home's loaded cards carry the old grouping: it reloads when it's shown again (HomeWindow.setDirty)
            plexapp.util.APP.trigger('change:versions_grouping', value=value)


class FileDetailsToggle:
    ID = 'versions_file_details'
    type = 'BOOL'
    userAware = False
    default = False

    def __init__(self):
        self.label = T(35612, 'Show file details by default')
        self.desc = T(
            35613,
            'Open the Versions menu with File details enabled. Toggling File details in the Versions menu also updates this setting.',
        )

    def should_show(self):
        return True

    def get(self, *args, **kwargs):
        return bool(util.getSetting(self.ID, False))

    def set(self, value):
        util.setSetting(self.ID, bool(value))


class Editor:
    type = 'BUTTON'
    userAware = True
    desc = T(35519, 'Select a row to move it with the remote, or drag it into position.')
    default = ''

    def __init__(self, name, label):
        self.ID = 'versions_edit_' + name
        self.name = name
        self.label = label

    def should_show(self):
        return True

    def valueLabel(self):
        return ''

    def edit(self):
        server = active_server()
        if not server:
            return
        prefs = ranking.read(server)
        if self.name == 'reset':
            for name in (*ranking.CRITERIA, 'disabled', 'inferred', 'order'):
                prefs.pop(name, None)
            ranking.save(server, prefs)
            return
        if self.name == 'preview':
            return preview(server, prefs)
        labels = {
            'order': ranking.CRITERIA,
            'resolution': ranking.RESOLUTIONS,
            'audio': ranking.AUDIO,
            'hdr': ranking.HDR,
        }.get(self.name)
        if self.name == 'library':
            labels = {'@opened': T(35520, 'Library I opened')}
            try:
                labels.update(
                    (str(s.key), str(s.title)) for s in server.library.sections() if s.type in ('movie', 'show')
                )
            except Exception:
                util.showNotification(T(35521, 'Could not load libraries. Please retry.'))
                return
        anchor = (325, util.vscalei(42), 'top-left') if kodigui.themeShipsTemplates() else None
        edit_ranks(server, prefs, self.name, self.label, labels, anchor=anchor)


def controls():
    items = [Toggle(k, label, 'ungrouped') for k, label in ranking.GROUPS.items()]
    items.append(Editor('order', T(35500, 'Ranking priority')))
    for key, label in ranking.CRITERIA.items():
        items.extend([Toggle(key, label, 'disabled'), Editor(key, T(35522, 'Rank {}').format(label.lower()))])
    items.extend(
        [
            FileDetailsToggle(),
            Toggle('inferred', T(35523, 'Use inferred audio formats'), 'inferred'),
            Editor('preview', T(35524, 'Preview selection')),
            Editor('reset', T(35525, 'Reset ranking')),
        ]
    )
    return tuple(items)


def move(groups, value, target, tie=False):
    result = [[v for v in group if v != value] for group in groups]
    if tie and 0 <= target < len(result):
        result[target].append(value)
        return [row for row in result if row]
    result = [row for row in result if row]
    result.insert(max(0, min(target, len(result))), [value])
    return result


class RankDialog(dialog.SelectDialog):
    drag = None
    PM4K_ROW_HEIGHT = 100  # script-plex-settings_select_dialog.xml.tpl; the Modern (2027) templates use ROW_HEIGHT

    def __init__(self, *args, **kwargs):
        self.reorder = kwargs.pop('reorder')
        self.drop = kwargs.pop('drop')
        super().__init__(*args, **kwargs)

    def onAction(self, action):
        if action == xbmcgui.ACTION_MOUSE_DRAG:
            if self.drag is None:
                self.drag = (self.optionsList.getSelectedPosition(), self.mouseYTrans(action.getAmount2()))
            return
        if action == getattr(xbmcgui, 'ACTION_MOUSE_DRAG_END', 109) and self.drag is not None:
            position, start = self.drag
            self.drag = None
            row_height = self.ROW_HEIGHT if kodigui.themeShipsTemplates() else util.vscalei(self.PM4K_ROW_HEIGHT)
            offset = round((self.mouseYTrans(action.getAmount2()) - start) / row_height)
            # rows, not ranks: tied values share a rank, so the row it's dropped on says where it goes
            if 0 <= position < len(self.options):
                target = max(0, min(len(self.options) - 1, position + offset))
                moved = self.drop(self.options[position][0], self.options[target][0]) if target != position else None
                if moved:
                    self.options, self.selectedIdx = moved
                    self.showOptions()
            return
        super().onAction(action)


def edit_ranks(server, prefs, name, heading, labels, anchor=None):
    absent = []  # (key, its old rank's index, a mate still listed): saved ranks of what the list lacks right now
    if name == 'order':
        groups = [[key] for key in ranking.order(prefs)]
    else:
        for i, group in enumerate(prefs.get(name, [])):
            mate = next((key for key in group if key in labels), None)
            absent.extend((key, i, mate) for key in group if key not in labels)
        groups = [[key for key in group if key in labels] for group in prefs.get(name, [])]
        groups = [group for group in groups if group]
        remaining = [key for key in labels if not any(key in row for row in groups)]
        if name == 'resolution':
            groups.extend([key] for key in remaining)
        elif remaining:
            groups.append(remaining)

    def rows():
        return [(key, (labels[key], str(i))) for i, group in enumerate(groups, 1) for key in group]

    def with_absent():
        saved = [list(group) for group in groups]
        for key, index, mate in absent:
            rank = next((group for group in saved if mate in group), None)
            if rank is not None:
                rank.append(key)
            else:
                saved.insert(min(index, len(saved)), [key])
        return saved

    def reorder(key, distance, tie=False):
        index = next(i for i, group in enumerate(groups) if key in group)
        target = index + distance
        if not tie and len(groups[index]) > 1 and distance < 0:
            target += 1
        groups[:] = move(groups, key, target, tie)
        prefs[name] = [group[0] for group in groups] if name == 'order' else with_absent()
        ranking.save(server, prefs)
        options = rows()
        return options, next(i for i, row in enumerate(options) if row[0] == key)

    def drop(key, onto):
        """Dragged onto another rank's row: going down it lands below that rank, going up above it."""
        index = next(i for i, group in enumerate(groups) if key in group)
        target = next(i for i, group in enumerate(groups) if onto in group)
        if target == index:
            return None
        # reorder() counts ranks from this one's: a tied value leaves its rank behind, which moves the count by one
        tied = len(groups[index]) > 1
        if target > index:
            return reorder(key, target - index + (1 if tied else 0))
        return reorder(key, target - index - (1 if tied else 0))

    def clicked(key):
        actions = [(-1, T(35526, 'Move up')), (1, T(35527, 'Move down'))]
        if name != 'order':
            if key not in groups[0]:
                actions.append((-2, T(35528, 'Tie with previous rank')))
            if key not in groups[-1]:
                actions.append((2, T(35529, 'Tie with next rank')))
        action = dialog.showOptionsDialog(labels[key], actions, non_playback=True, menu=True, anchor=anchor)
        if action is None:
            options = rows()
            return options, next(i for i, row in enumerate(options) if row[0] == key)
        return reorder(key, 1 if action > 0 else -1, abs(action) == 2)

    dialog.showOptionsDialog(
        heading, rows(), non_playback=True, menu=True, cls=RankDialog, reorder=reorder, drop=drop,
        on_choice=clicked, anchor=anchor
    )


def preview(server, prefs):
    from . import version_menu

    active = version_menu.current()
    if not active or active.video.server is not server:
        util.showNotification(T(35530, 'Open a movie to preview version ranking.'))
        return
    best, reason = version_menu.automatic(active, prefs)
    if best:
        util.messageDialog(T(35531, 'Automatic'), version_menu.describe(best) + ' - ' + reason)
