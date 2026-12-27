"""Hushcut desktop application for Windows."""
from pathlib import Path
import json
import re
import sys
import os
import time
import subprocess
from PySide6 import QtSvg  # Load Qt SVG before Fusion initializes image plugins on Windows.
from PySide6.QtCore import Qt,QTimer,QSize,QDir
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QFrame,QPushButton,QLabel,
    QVBoxLayout,QHBoxLayout,QComboBox,QCheckBox,QSpinBox,QDoubleSpinBox,QListWidget,
    QListWidgetItem,QPlainTextEdit,QLineEdit,QTableWidget,QTableWidgetItem,QHeaderView,
    QAbstractItemView,QFileDialog,QMessageBox,QScrollArea,QDialog,QDialogButtonBox,
    QProgressBar,QSizePolicy,QStackedWidget)
from PySide6.QtGui import QShortcut,QKeySequence
import audio_engine as a
from jobs import Track,Batch,Settings,Recognizer,MediaScan
from timings import COPY,RECIPE,SKIP,MUTE,OUTPUTS,load_map
import decisions
from language import Policy,LEVELS,MILD,MODERATE,lines
from appearance import set_theme,ThemePicker
from recognition import HOME,MODELS,atomic_json
from preview import Waveform,icon
from review import ReviewIndex,ReviewDelegate,RowPeek,HIGHLIGHT,masked_text,normalized

HERE = Path(__file__).resolve().parent
VERSION = '1.0.0b5'
CONFIG = HOME/'settings.json'

def label(text,name='',wrap=False):
    x = QLabel(text)
    x.setTextFormat(Qt.PlainText)
    x.setObjectName(name)
    x.setWordWrap(wrap)
    return x

def button(text,callback,name=''):
    x = QPushButton(text)
    x.setObjectName(name)
    x.clicked.connect(callback)
    x.setCursor(Qt.PointingHandCursor)
    return x

def row(*args):
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for x in args:
        if x is None:
            layout.addStretch()
        else:
            layout.addWidget(x)
    return layout

def column(parent,margin=0,spacing=10):
    lay = QVBoxLayout(parent)
    lay.setContentsMargins(margin,margin,margin,margin)
    lay.setSpacing(spacing)
    return lay

def section(name,width=0):
    f = QFrame()
    f.setObjectName(name)
    if width:
        f.setFixedWidth(width)
    return f

def combo(items,initial):
    w = QComboBox()
    w.addItems(list(items))
    w.setCurrentText(initial)
    return w

def line():
    x = section('line')
    x.setFixedHeight(1)
    return x

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f'Hushcut  •  Audio and movie editor  ·  v{VERSION}')
        self.setWindowIcon(icon())
        self.setAcceptDrops(True)
        self.resize(1240,800)
        self.tracks = []
        self.scans = set()
        self.busy = False
        self.engine = Recognizer()
        self.worker = None
        self.closing = False
        self.timer = QTimer(self,singleShot=True,interval=350)
        self.timer.timeout.connect(self.rematch)
        self.dirty = set()
        self.save_timer = QTimer(self,singleShot=True,interval=350)
        self.save_timer.timeout.connect(self.flush_reviews)
        try:
            prefs = json.loads(CONFIG.read_text(encoding='utf8'))
        except (OSError,ValueError):
            prefs = {}
        self.builtins = prefs.get('builtins',a.DEFAULTS)
        self.allowed = prefs.get('allowed','')
        self.mild = frozenset(prefs.get('mild',MILD))
        self.moderate = frozenset(prefs.get('moderate',MODERATE))
        self.ask_words = prefs.get('ask_words','')
        self.profanity = a.phrase_tree(self.builtins)
        self.view = None
        self.view_track = None
        root = section('workspace')
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        layout.addWidget(self.sidebar())
        self.theme.setCurrentText(prefs.get('theme','Dark' if prefs.get('dark') else 'Harbor'))
        set_theme(self.theme.currentText())
        self.theme.currentTextChanged.connect(set_theme)
        body = QWidget()
        main = column(body,0,0)
        panels = QHBoxLayout()
        panels.setSpacing(0)
        panels.addWidget(self.editor(),1)
        panels.addWidget(self.controls(prefs))
        main.addLayout(panels,1)
        main.addWidget(self.footer())
        layout.addWidget(body,1)
        self.peek = RowPeek(self)
        self.mode.currentTextChanged.connect(self.mode_hint)
        self.outkind.currentTextChanged.connect(self.mode_hint)
        self.outkind.currentTextChanged.connect(self.refresh)
        self.scope.currentIndexChanged.connect(self.refresh)
        for signal in (self.mode.currentTextChanged,self.model.currentTextChanged,self.pad.valueChanged,
                       self.fast.toggled,self.dest.textChanged):
            signal.connect(self.refresh)
        self.soundtrack.currentIndexChanged.connect(self.choose_track)
        self.pad.valueChanged.connect(self.paint_spans)
        self.custom.textChanged.connect(lambda:self.timer.start())
        self.builtin.toggled.connect(self.level.setEnabled)
        self.builtin.toggled.connect(self.context_check.setEnabled)
        self.builtin.toggled.connect(self.rematch)
        self.level.currentTextChanged.connect(self.rematch)
        self.context_check.toggled.connect(self.rematch)
        self.mask.toggled.connect(self.change_mask)
        self.quiet.toggled.connect(self.quiet_changed)
        self.quiet_changed()
        self.custom.textChanged.connect(self.refresh)
        self.auto.toggled.connect(self.refresh)
        self.queue.currentRowChanged.connect(self.review)
        self.table.currentCellChanged.connect(self.select_hit)
        self.table.itemChanged.connect(self.tick)
        self.mode_hint()
        self.review()

    def sidebar(self):
        side = section('queue',232)
        box = column(side,17,12)
        mark = label('')
        mark.setPixmap(self.windowIcon().pixmap(34,34))
        box.addLayout(row(mark,label('Hushcut','brand'),None))
        self.theme = ThemePicker()
        box.addLayout(row(label('THEME','section'),None,self.theme))
        self.count = label('QUEUE  /  0','section')
        self.clear = button('Clear',self.clear_queue,'link')
        box.addLayout(row(self.count,None,self.clear))
        self.add = button('＋  Files',self.pick_files,'add')
        self.folder = button('Folder',self.pick_folder)
        box.addLayout(row(self.add,self.folder))
        self.queue = QListWidget()
        self.queue.setWordWrap(True)
        self.queue.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.queue.setTextElideMode(Qt.ElideMiddle)
        self.queue.setSpacing(2)
        box.addWidget(self.queue,1)
        self.remove = button('Remove selected',self.remove_selected)
        box.addWidget(self.remove)
        box.addSpacing(8)
        box.addWidget(label('●   Local processing','section'))
        box.addWidget(label('Audio stays on this PC.','small'))
        return side

    def editor(self):
        area = QWidget()
        box = column(area,22,12)
        self.head = label('WORKSPACE','section')
        self.reveal = button('Last output',self.open_output,'link')
        self.load_btn = button('Load map',self.load_decisions,'link')
        self.load_btn.setToolTip('Restore checkbox choices and timing from a saved Hushcut JSON map or recipe.')
        self.review_saved = label('','sub')
        box.addLayout(row(self.head,None,self.review_saved,self.load_btn,self.reveal))
        self.title = label('Audio cleanup','title')
        self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        box.addWidget(self.title)
        self.detail = label('','sub',True)
        box.addWidget(self.detail)
        self.movie_panel = QWidget()
        movie = column(self.movie_panel,0,4)
        self.soundtrack = QComboBox()
        self.soundtrack.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        movie.addLayout(row(label('Audio track','bold'),self.soundtrack))
        self.track_info = label('','small',True)
        movie.addWidget(self.track_info)
        box.addWidget(self.movie_panel)
        self.empty = section('empty')
        empty = column(self.empty,26,14)
        empty.addStretch()
        badge = label('')
        badge.setPixmap(self.windowIcon().pixmap(64,64))
        empty.addWidget(badge,0,Qt.AlignCenter)
        self.prompt = label('','big',True)
        self.hint = label('','sub',True)
        for text in (self.prompt,self.hint):
            text.setAlignment(Qt.AlignCenter)
            empty.addWidget(text)
        self.browse = button('Choose files',self.pick_files,'primary')
        empty.addWidget(self.browse,0,Qt.AlignCenter)
        self.types = label('M4B  ·  M4A  ·  MP3  ·  AAC  ·  OGG\nMKV  ·  MP4  ·  M4V','section')
        self.types.setAlignment(Qt.AlignCenter)
        empty.addWidget(self.types,0,Qt.AlignCenter)
        empty.addStretch()
        box.addWidget(self.empty,1)
        self.edit = QWidget()
        ed = column(self.edit,0,10)
        self.wave = Waveform()
        ed.addWidget(self.wave)
        self.original = button('▶  Original',lambda:self.listen(False))
        self.selection = button('▶  Selection',lambda:self.listen(False,True))
        self.selection.setToolTip('Hear only the current edit including padding, even if unchecked.')
        self.fit_btn = button('Fit',self.fit_hit,'link')
        self.fit_btn.setToolTip('Fit the selected word to nearby pauses. Reset restores recognition times.')
        self.wave.available.connect(self.selection.setEnabled)
        self.wave.available.connect(lambda ready:self.fit_btn.setEnabled(ready and not self.busy))
        self.edited = button('▶  Edited',lambda:self.listen(True))
        self.edited.setToolTip('Preview this row and nearby checked edits. Unchecked rows stay out of the export.')
        self.stop_sound = button('Stop',self.wave.stop,'link')
        self.wave.available.connect(self.original.setEnabled)
        self.wave.available.connect(self.edited.setEnabled)
        self.wave.available.connect(self.stop_sound.setEnabled)
        self.checked = label('','teal')
        ed.addLayout(row(self.original,self.selection,self.edited,self.stop_sound,None,self.checked))
        self.begin,self.end = QDoubleSpinBox(),QDoubleSpinBox()
        for w in (self.begin,self.end):
            w.setRange(0,9999999)
            w.setDecimals(3)
            w.setSingleStep(.025)
            w.setSuffix(' s')
            w.setMinimumWidth(110)
            w.setKeyboardTracking(False)
            w.valueChanged.connect(self.adjust_time)
        self.reset_time = button('Reset',self.reset_hit,'link')
        ed.addLayout(row(label('Start','sub'),self.begin,label('End','sub'),self.end,None,self.fit_btn,self.reset_time))
        self.search = QLineEdit()
        self.search.setPlaceholderText('Find a match or context   (Ctrl+F)')
        self.find_key = QShortcut(QKeySequence.Find,self.edit)
        self.find_key.activated.connect(self.search.setFocus)
        self.find_key.activated.connect(self.search.selectAll)
        self.clear_search = QShortcut(QKeySequence('Escape'),self.search)
        self.clear_search.setContext(Qt.WidgetShortcut)
        self.clear_search.activated.connect(self.search.clear)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.matches = label('','sub')
        self.check_all = button('All',lambda:self.mark(True),'link')
        self.check_none = button('None',lambda:self.mark(False),'link')
        self.check_all.setToolTip('Check all visible rows')
        self.check_none.setToolTip('Uncheck all visible rows')
        self.uncertain = QCheckBox('Review')
        self.uncertain.setToolTip('Show only occurrences that need a Keep or Edit decision.')
        self.uncertain.toggled.connect(lambda:self.filter(self.search.text()))
        ed.addLayout(row(self.search,self.matches,self.uncertain,self.check_all,self.check_none))
        self.decision = section('decision')
        banner = QHBoxLayout(self.decision)
        banner.setContentsMargins(10,5,8,5)
        self.reason = label('','',True)
        self.reason.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.keep_btn = button('Keep',lambda:self.resolve(False))
        self.edit_btn = button('Edit',lambda:self.resolve(True))
        banner.addWidget(self.reason,1)
        banner.addWidget(self.keep_btn)
        banner.addWidget(self.edit_btn)
        ed.addWidget(self.decision)
        self.table = QTableWidget(0,4)
        self.delegate = ReviewDelegate(self.table)
        for col in (2,3):
            self.table.setItemDelegateForColumn(col,self.delegate)
        self.table.setHorizontalHeaderLabels(['Edit','Time','Match','Context'])
        self.table.horizontalHeaderItem(3).setToolTip('Bold words are matches. The underline marks this row’s occurrence.')
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(37)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        self.table.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
        for i,width in enumerate([48,88,120]):
            self.table.setColumnWidth(i,width)
        self.resize_rows = QTimer(self,singleShot=True,interval=85)
        self.resize_rows.timeout.connect(self.table.resizeRowsToContents)
        self.table.horizontalHeader().sectionResized.connect(lambda *_:self.resize_rows.start())
        ed.addWidget(self.table,1)
        box.addWidget(self.edit,1)
        self.error = label('','error',True)
        self.error.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.error)
        return area

    def controls(self,p):
        scroller = QScrollArea()
        scroller.setFixedWidth(294)
        scroller.setWidgetResizable(True)
        scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        panel = section('options')
        scroller.setWidget(panel)
        box = column(panel,16,7)
        box.addWidget(label('WORD LIST','section'))
        self.builtin = QCheckBox('Profanity filter')
        self.builtin.setChecked(p.get('builtin',True))
        box.addLayout(row(self.builtin,None,button('Edit list',self.edit_builtin,'link')))
        self.level = combo(LEVELS,p.get('level',LEVELS[0]))
        self.level.setEnabled(self.builtin.isChecked())
        self.level_hint = label('','small',True)
        box.addWidget(self.level)
        box.addWidget(self.level_hint)
        self.context_check = QCheckBox('Review ambiguous uses')
        self.context_check.setToolTip('Pause export for uncertain meanings. Check each use with Keep or Edit.')
        self.context_check.setChecked(p.get('context',True))
        self.context_check.setEnabled(self.builtin.isChecked())
        box.addWidget(self.context_check)
        self.level_help()
        box.addLayout(row(label('Custom words','bold'),None,button('Import .txt',self.import_txt,'link')))
        self.custom = QPlainTextEdit()
        self.custom.setPlainText(p.get('custom',''))
        self.custom.setPlaceholderText('One word or phrase per line')
        self.custom.setMinimumHeight(74)
        self.custom.setMaximumHeight(120)
        box.addWidget(self.custom,1)
        box.addWidget(label('Changes update matches automatically.','small',True))
        box.addWidget(line())
        box.addWidget(label('REVIEW','section'))
        self.mask = QCheckBox('Mask profanity with asterisks')
        self.mask.setChecked(p.get('mask',True))
        self.mask.setToolTip('Mask profanity in match results and file names. Search still uses the original words.')
        self.quiet = QCheckBox('Quieter profanity in Original')
        self.quiet.setChecked(p.get('quiet',False))
        self.quiet.setToolTip('Reduce detected profanity by 18 dB in Original previews only, even for unchecked words.')
        box.addWidget(self.mask)
        box.addWidget(self.quiet)
        self.fit_custom = QCheckBox('Fit custom words on analysis')
        self.fit_custom.setChecked(p.get('fit_custom',True))
        self.fit_custom.setToolTip('Find pauses on Analyze or Refresh matches. Skips adjusted rows, profanity and raw AAC.')
        box.addWidget(self.fit_custom)
        box.addWidget(line())
        box.addWidget(label('EXPORT','section'))
        self.auto = QCheckBox('Export newly analyzed files')
        self.auto.setToolTip('Applies once. Reopened reviews and files needing decisions wait for manual export.')
        box.addWidget(self.auto)
        self.outkind = combo(OUTPUTS,p.get('output',COPY))
        self.outkind.setToolTip('Choose a new media file or a timing map for the original.')
        box.addLayout(row(label('Save as','sub'),None,self.outkind))
        self.mode = combo(['Mute','Beep','Cut'],p.get('mode','Mute'))
        self.pad = QSpinBox()
        self.pad.setRange(0,1000)
        self.pad.setSingleStep(25)
        self.pad.setValue(p.get('pad',150))
        self.pad.setSuffix(' ms')
        self.method_label = label('Method','sub')
        box.addLayout(row(self.method_label,None,self.mode))
        box.addLayout(row(label('Padding per side','sub'),None,self.pad))
        self.mode_desc = label('','small',True)
        box.addWidget(self.mode_desc)
        self.fast = QCheckBox('Fast encoding')
        self.fast.setChecked(p.get('fast',True))
        self.fast.setToolTip('Prefer Windows AAC for supported audio and faster encoder settings. Up to four files at once. Uncheck for the original settings.')
        box.addWidget(self.fast)
        box.addWidget(line())
        box.addWidget(label('RECOGNITION','section'))
        self.model = combo(MODELS,p.get('model','Small · English'))
        box.addWidget(self.model)
        self.device = combo(['Auto','GPU','CPU'],p.get('device','Auto'))
        box.addLayout(row(label('Processor','sub'),None,self.device))
        box.addWidget(label('Auto prefers NVIDIA. New models download on first use.','small',True))
        box.addWidget(line())
        box.addLayout(row(label('OUTPUT','section'),None,button('Reset folder',self.reset_folder,'link')))
        self.dest = QLineEdit(p.get('folder',''))
        self.dest.setReadOnly(True)
        self.dest.setClearButtonEnabled(False)
        self.dest.setPlaceholderText('Beside original files')
        self.dest.setToolTip(self.dest.text())
        box.addLayout(row(self.dest,button('…',self.output_dir)))
        return scroller

    def footer(self):
        foot = section('foot')
        box = column(foot,15,8)
        self.progress = QProgressBar()
        self.progress.setRange(0,1000)
        self.progress.setTextVisible(False)
        box.addWidget(self.progress)
        self.message = label('Add files to start.','sub',True)
        self.hover_help = label('','teal',True)
        self.status = QStackedWidget()
        self.status.addWidget(self.message)
        self.status.addWidget(self.hover_help)
        self.scope = combo(['All files','Current file'],'All files')
        self.scope.setAccessibleName('Queue action scope')
        self.scope.setToolTip('Apply analysis and export to the whole queue or only the highlighted file.')
        self.run_btn = button('Analyze queue',lambda:self.launch(True),'primary')
        self.save_btn = button('Export edits',lambda:self.launch(False))
        self.cancel = button('Cancel',self.cancel_work)
        actions = row(self.status,self.scope,self.cancel,self.run_btn,self.save_btn)
        actions.setStretch(0,1)
        box.addLayout(actions)
        return foot

    def current(self):
        n = self.queue.currentRow()
        return self.tracks[n] if 0<=n<len(self.tracks) else None

    def current_hit(self):
        track = self.current()
        n = self.table.currentRow()
        return track.hits[n] if track and 0<=n<len(track.hits) else None

    def level_help(self):
        descriptions = ('Includes all listed terms except your allowed words.',
                        'Filters moderate and strong language. Allows mild words.',
                        'Filters only the strong group. Allows mild and moderate terms.')
        text = descriptions[self.level.currentIndex()] if self.builtin.isChecked() else 'Only your custom words will be edited.'
        self.level_hint.setText(text)

    def policy(self):
        return Policy(self.builtins,self.custom.toPlainText(),self.builtin.isChecked(),
                      self.level.currentText(),self.allowed,self.ask_words,self.context_check.isChecked(),
                      self.mild,self.moderate)

    def entries(self):
        return self.policy().entries()

    def prefs(self):
        return dict(builtin=self.builtin.isChecked(),builtins=self.builtins,custom=self.custom.toPlainText(),
                    theme=self.theme.currentText(),dark=self.theme.currentText()=='Dark',
                    level=self.level.currentText(),context=self.context_check.isChecked(),
                    allowed=self.allowed,ask_words=self.ask_words,
                    mild=sorted(self.mild),moderate=sorted(self.moderate),
                    output=self.outkind.currentText(),fast=self.fast.isChecked(),
                    mask=self.mask.isChecked(),quiet=self.quiet.isChecked(),fit_custom=self.fit_custom.isChecked(),
                    mode=self.mode.currentText(),pad=self.pad.value(),model=self.model.currentText(),
                    device=self.device.currentText(),folder=self.dest.text())

    def persist(self):
        try:
            atomic_json(CONFIG,self.prefs())
        except OSError as exc:
            self.message.setText('Could not save settings: '+str(exc))

    def flush_reviews(self):
        self.save_timer.stop()
        for t in list(self.dirty):
            try:
                decisions.save(t)
            except OSError as error:
                self.message.setText('Could not save the review. '+str(error))
                self.review_saved.setText('Save failed')
                return False
            self.dirty.remove(t)
        if self.current() and self.current().sig:
            self.review_saved.setText('Review saved' if self.current().saved_rows else '')
        return True

    def changed(self,t):
        t.revision += 1
        if t.sig and t.words is not None:
            self.dirty.add(t)
            self.save_timer.start()
            if t is self.current():
                self.review_saved.setText('Saving…')
        if t.output:
            t.status = 'Edits changed'
        self.show_track(t)

    def load_decisions(self):
        if self.timer.isActive():
            self.rematch()
        t = self.current()
        if not t or not t.hits or self.busy:
            return
        name,_ = QFileDialog.getOpenFileName(self,'Load review decisions',str(t.path.parent),
                                               'Hushcut maps (*.hushcut.json *.hushcut.recipe.json)')
        if not name:
            return
        try:
            rows,pad,method = load_map(Path(name),t)
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,'Cannot load map',str(exc))
            return
        if QMessageBox.question(self,'Restore review?',
                f'Replace the decisions and times for {len(rows)} matches in this file? '
                f'This also sets padding to {pad} ms and the copy method to {method} for the queue.')!=QMessageBox.Yes:
            return
        decisions.restore(t.hits,rows,explicit=True)
        self.mode.setCurrentText(method)
        self.pad.setValue(pad)
        self.uncertain.setChecked(False)
        self.changed(t)
        self.review()
        self.message.setText('Review restored. Check the output type before exporting.')

    def scoped(self):
        if len(self.tracks)>1 and self.scope.currentIndex()==1:
            return [self.current()] if self.current() else []
        return self.tracks

    def needs_scan(self,t):
        return (t.words is None or t.needs_analysis or
                bool(t.model and t.model!=MODELS[self.model.currentText()]))

    def export_key(self,t):
        return (t.revision,t.sig,t.model,t.audio,self.outkind.currentText(),self.edit_method(),
                self.pad.value(),self.dest.text(),self.fast.isChecked() if self.outkind.currentText()==COPY else None)

    def export_plan(self):
        active = self.scoped()
        eligible = [t for t in active if t.hits and not self.needs_scan(t) and
                    (self.outkind.currentText()!=COPY or any(h.enabled and not h.pending for h in t.hits))]
        changed = [t for t in eligible if t.saved_export!=self.export_key(t)]
        return changed or eligible, bool(eligible and not changed)

    def refresh(self):
        active = bool(self.tracks)
        scoped = self.scoped()
        missing = sum(self.needs_scan(t) for t in scoped)
        waiting = sum(h.pending for t in scoped for h in t.hits)
        idle = not self.busy and not self.scans
        self.scope.setVisible(len(self.tracks)>1 and not self.busy)
        self.scope.setEnabled(idle)
        self.count.setText(f'QUEUE  /  {len(self.tracks)}')
        for w in (self.clear,self.remove):
            w.setEnabled(active and not self.busy)
        self.add.setEnabled(not self.busy)
        self.folder.setEnabled(not self.busy)
        self.run_btn.setEnabled(bool(scoped) and idle and bool(self.entries().strip()))
        self.run_btn.setVisible(not self.busy)
        self.auto.setVisible(bool(missing or not active))
        title = 'Analyze + export' if self.auto.isChecked() else 'Analyze'
        self.run_btn.setText('Opening…' if self.scans else f'{title} ({missing})' if missing else
                             'Refresh matches' if active else 'Analyze')
        self.run_btn.setToolTip('Process only files that need analysis.' if missing or not active else
                                 'Recheck timings and matches using the speech cache. Keeps your decisions.')
        for btn,primary in ((self.run_btn,missing or not active),(self.save_btn,not missing and active)):
            name = 'primary' if primary else ''
            if btn.objectName()!=name:
                btn.setObjectName(name)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
        plan,repeat = self.export_plan()
        total = sum(h.enabled and not h.pending for t in plan for h in t.hits)
        copy = self.outkind.currentText()==COPY
        caption = {COPY:'Export checked',RECIPE:'Save recipes'}.get(self.outkind.currentText(),'Save maps')
        if repeat:
            caption = 'Export again' if copy else 'Save again'
        count = total if copy else len(plan)
        self.save_btn.setText(f'Review {waiting}' if waiting and not missing else
                              (f'{caption} ({count})' if count else caption))
        self.save_btn.setToolTip('Analyze the remaining files first.' if missing else
              'Go to the next unresolved occurrence.' if waiting else
              'Check at least one match to export a clean copy.' if copy and not count else
              f'{len(plan)} file(s), {total} checked edits. Only checked edits affect playback.')
        self.save_btn.setVisible(not self.busy and active and not self.scans and not missing)
        self.save_btn.setEnabled(bool(count or waiting) and idle and not missing)
        self.soundtrack.setEnabled(idle and bool(self.current() and self.current().choices))
        self.auto.setEnabled(idle)
        self.model.setEnabled(idle)
        self.cancel.setVisible(self.busy)
        self.progress.setVisible(self.busy)
        self.findChild(QFrame,'options').setEnabled(not self.busy)
        for w in (self.begin,self.end,self.reset_time,self.check_all,self.check_none):
            w.setEnabled(not self.busy and bool(self.current_hit()))
        self.table.setEnabled(not self.busy)
        self.decision.setEnabled(not self.busy)
        self.uncertain.setEnabled(not self.busy)
        self.fit_btn.setEnabled(not self.busy and self.wave.data is not None)
        t = self.current()
        hit = self.current_hit()
        self.decision.setVisible(bool(hit and hit.pending))
        self.reason.setText(hit.reason if hit and hit.pending else '')
        self.reveal.setVisible(bool(t and t.output))
        self.load_btn.setVisible(bool(t and t.hits and t.sig))
        self.load_btn.setEnabled(idle)
        if t:
            pending = sum(h.pending for h in t.hits)
            self.uncertain.setText(f'Review ({pending})')
            self.uncertain.setVisible(bool(pending or self.uncertain.isChecked()))
            n = sum(h.enabled for h in t.hits)
            self.checked.setText(f'{n} of {len(t.hits)} checked')
        self.save_btn.setAccessibleDescription(self.save_btn.toolTip())

    def safe(self,text):
        return masked_text(text,self.profanity) if self.mask.isChecked() else text

    def show_track(self,t):
        i = self.tracks.index(t)
        item = self.queue.item(i)
        metrics = self.queue.fontMetrics()
        txt = metrics.elidedText(self.safe(t.path.name),Qt.ElideMiddle,154)
        pending = sum(h.pending for h in t.hits)
        summary = f'{pending} to review' if pending and not t.error else t.status
        item.setText(txt+'\n'+metrics.elidedText(summary,Qt.ElideRight,154))
        item.setToolTip(self.safe(str(t.path)+'\n'+(t.error or str(t.output or t.status))))

    def change_mask(self):
        self.peek.clear()
        for track in self.tracks:
            self.show_track(track)
        t = self.current()
        if not t:
            return
        self.file_labels(t)
        self.track_options(t)
        if self.view:
            self.table.blockSignals(True)
            for i,pair in enumerate(self.view.rows):
                for col,cell in enumerate(pair,2):
                    cell.display(self.table.item(i,col),self.mask.isChecked())
            self.table.blockSignals(False)
            self.filter(self.search.text())
            self.resize_rows.start()

    def file_labels(self,t):
        self.title.setText(self.title.fontMetrics().elidedText(self.safe(t.path.name),Qt.ElideMiddle,max(350,self.title.width())) if t else 'Audio and movie cleanup')
        self.title.setToolTip(self.safe(str(t.path)) if t else '')
        self.error.setText(self.safe(t.error)[-450:] if t else '')
        self.error.setVisible(bool(t and t.error))

    def review(self):
        self.peek.clear()
        self.delegate.rows = ()
        t = self.current()
        same = t is self.view_track
        previous = self.table.currentRow()
        self.view_track = t
        self.view = None
        self.wave.reset()
        if not same:
            self.uncertain.setChecked(False)
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        ready = t and t.words is not None
        self.review_saved.setText(('Saving…' if t in self.dirty else 'Review saved' if t.saved_rows else '') if t else '')
        found = bool(ready and t.hits)
        self.head.setText('REVIEW EDITS' if ready else 'WORKSPACE')
        self.file_labels(t)
        self.track_options(t)
        self.empty.setVisible(not found)
        self.edit.setVisible(found)
        self.browse.setVisible(not t)
        self.types.setVisible(not t)
        if not t:
            self.detail.setText('Filter words and phrases, then save a separate copy.')
            self.prompt.setText('Drop files here')
            self.hint.setText('Add audiobooks, recordings or movies.')
        elif not ready:
            self.detail.setText('Source files stay unchanged.')
            self.prompt.setText(t.status)
            self.hint.setText('Check the error details below.' if t.error else
                              'Checking for saved work…' if self.scans else
                              'Choose your word list, then select Analyze.' if not self.busy else
                              'Processing locally. Long recordings save progress as they go.')
        else:
            m = t.meta
            self.detail.setText(f"{a.stamp(m['duration'])}   •   {m['codec'].upper()}   •   {len(t.words):,} words   •   {t.model}   •   {t.runtime}")
            self.prompt.setText('No matches found' if t.words else 'No speech detected')
            self.hint.setText('Try another phrase or recognition model. Files with no edits are skipped.')
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        if found:
            self.view = ReviewIndex(t,self.profanity)
            self.delegate.rows = self.view.rows
            self.table.setRowCount(len(t.hits))
            for i,h in enumerate(t.hits):
                tick = QTableWidgetItem()
                tick.setCheckState(Qt.PartiallyChecked if h.pending else Qt.Checked if h.enabled else Qt.Unchecked)
                tick.setToolTip(h.reason if h.pending else 'Checked rows are edited.')
                self.table.setItem(i,0,tick)
                self.table.setItem(i,1,QTableWidgetItem(a.stamp(h.start+self.delay())))
                for j,model in enumerate(self.view.rows[i],2):
                    cell = QTableWidgetItem()
                    model.display(cell,self.mask.isChecked())
                    self.table.setItem(i,j,cell)
            self.table.selectRow(previous if same and 0<=previous<len(t.hits) else 0)
            self.filter(self.search.text())
            self.table.resizeRowsToContents()
        self.table.blockSignals(False)
        if found:
            self.select_hit()
        self.refresh()


    def delay(self):
        t = self.current()
        return t.meta.get('offset',0) if t else 0

    def select_hit(self,*_):
        h = self.current_hit()
        if h:
            for control,value in [(self.begin,h.start),(self.end,h.end)]:
                control.blockSignals(True)
                control.setMinimum(max(0,self.delay()))
                duration = self.current().meta.get('duration')
                control.setMaximum(max(h.end,duration)+self.delay() if duration else 9999999)
                control.setValue(value+self.delay())
                control.blockSignals(False)
            self.wave.load(self.current().path,h,self.current().audio,self.delay())
            self.paint_spans()
        else:
            self.wave.reset()
        self.refresh()

    def adjust_time(self):
        hit = self.current_hit()
        if hit:
            if self.end.value()<=self.begin.value():
                self.select_hit()
                return
            if hit.original is None:
                hit.original = (hit.start,hit.end)
            a0,b0 = self.begin.value()-self.delay(),self.end.value()-self.delay()
            hit.limits = (hit.limits[0] if abs(a0-hit.start)<.0005 else None,
                          hit.limits[1] if abs(b0-hit.end)<.0005 else None)
            hit.start,hit.end = a0,b0
            self.changed(self.current())
            self.table.item(self.table.currentRow(),1).setText(a.stamp(self.begin.value()))
            self.refresh()
            if hit.start<self.wave.start+.25 or hit.end>self.wave.end-.25:
                self.wave.load(self.current().path,hit,self.current().audio,self.delay())
            self.paint_spans()

    def fit_hit(self):
        from boundaries import fit
        h = self.current_hit()
        if not h or self.busy or self.wave.data is None:
            return
        if not fit(h,self.wave.data,self.wave.rate,self.wave.start):
            self.message.setText('No clear pause found. Adjust Start or End and check Selection.')
            return
        self.table.item(self.table.currentRow(),1).setText(a.stamp(h.start+self.delay()))
        self.select_hit()
        self.changed(self.current())
        self.message.setText('Fitted to nearby pauses. Check Selection before exporting.')

    def reset_hit(self):
        h = self.current_hit()
        if h and h.original:
            h.start,h.end = h.original
            h.limits = (None,None)
            h.original = None
            self.changed(self.current())
            self.table.item(self.table.currentRow(),1).setText(a.stamp(h.start+self.delay()))
            self.select_hit()

    def paint_spans(self):
        track = self.current()
        hit = self.current_hit()
        hits = track.hits if track else []
        if hit and (not hit.enabled or hit.pending):
            # Audition this row as checked without changing the actual export decision.
            from dataclasses import replace
            hits = [replace(x,enabled=True,decided=True) if x is hit else x for x in hits]
        self.wave.spans = a.regions(hits,self.pad.value()/1000)
        if hit:
            left,right = a.interval(hit,self.pad.value()/1000)
            fitted = ' · Padding limited at fitted edges' if hit.limits!=(None,None) else ''
            self.selection.setToolTip(f'Hear {left+self.delay():.3f}–{right+self.delay():.3f} s including padding{fitted}')
            self.fit_btn.setText('Fitted' if fitted else 'Fit')
        self.wave.update()

    def quiet_changed(self):
        self.wave.stop()
        self.original.setText('▶  Original')
        self.original.setToolTip('Detected profanity is 18 dB quieter. Other words play at normal volume.'
            if self.quiet.isChecked() else 'Play the original recording at normal volume.')

    def listen(self,edited,selection=False):
        try:
            quiet = self.view.quiet_intervals(self.current()) if self.view and self.quiet.isChecked() and not edited else ()
            if selection and self.current_hit():
                bounds = a.interval(self.current_hit(),self.pad.value()/1000)
                self.wave.play(None,quiet,(bounds[0],min(bounds[1],self.current().meta['duration'])))
            else:
                self.wave.play(self.edit_method() if edited else None,quiet)
        except (RuntimeError,OSError) as exc:
            self.message.setText(str(exc))

    def tick(self,cell):
        t = self.current()
        if t and cell.column()==0:
            hit = t.hits[cell.row()]
            if cell.checkState()==Qt.PartiallyChecked:
                return
            hit.decide(cell.checkState()==Qt.Checked)
            self.table.blockSignals(True)
            cell.setToolTip('Checked rows are edited.')
            self.table.blockSignals(False)
            self.after_decision()

    def resolve(self,enabled):
        h = self.current_hit()
        if not h or self.busy:
            return
        row = self.table.currentRow()
        cell = self.table.item(row,0)
        cell.setCheckState(Qt.Checked if enabled else Qt.Unchecked)
        self.wave.stop()
        if not self.uncertain.isChecked():
            for i in range(row+1,len(self.current().hits)):
                if self.current().hits[i].pending and not self.table.isRowHidden(i):
                    self.table.selectRow(i)
                    break

    def after_decision(self):
        t = self.current()
        if t.status=='Needs review' and not any(h.pending for h in t.hits):
            t.status = 'Ready to export'
        self.changed(t)
        if self.uncertain.isChecked():
            if any(h.pending for h in t.hits):
                self.filter(self.search.text())
            else:
                self.uncertain.setChecked(False)
        self.paint_spans()
        self.refresh()
        if not any(h.pending for h in t.hits):
            self.message.setText('Only checked rows are exported. Edited previews the selected row.')

    def next_review(self):
        for t in self.scoped():
            if any(h.pending for h in t.hits):
                self.queue.setCurrentRow(self.tracks.index(t))
                self.search.clear()
                self.uncertain.setChecked(True)
                self.filter('')
                self.message.setText('Keep preserves this use. Edit applies your chosen method.')
                return True
        return False

    def mark(self,enabled):
        self.table.blockSignals(True)
        for i,h in enumerate(self.current().hits):
            if not self.table.isRowHidden(i):
                h.decide(enabled)
                self.table.item(i,0).setToolTip('Checked rows are edited.')
                self.table.item(i,0).setCheckState(Qt.Checked if enabled else Qt.Unchecked)
        self.table.blockSignals(False)
        self.after_decision()

    def filter(self,text):
        self.peek.clear()
        if not self.view:
            return
        pattern = re.compile(re.escape(normalized(text)),re.I) if text else None
        blocked = self.table.blockSignals(True)
        first = None
        count = 0
        for i,pair in enumerate(self.view.rows):
            show = not pattern
            for j,cell in enumerate(pair,2):
                spans = cell.highlights(pattern,self.mask.isChecked())
                self.table.item(i,j).setData(HIGHLIGHT,spans)
                show = show or bool(spans)
            if self.uncertain.isChecked() and not self.current().hits[i].pending:
                show = False
            if self.table.isRowHidden(i)==show:
                self.table.setRowHidden(i,not show)
            if show:
                count += 1
                if first is None:
                    first = i
        self.matches.setText((f'{count} shown' if count else 'No results') if pattern else '')
        self.table.blockSignals(blocked)
        if first is None:
            self.table.clearSelection()
            self.table.setCurrentCell(-1,-1)
        elif self.table.currentRow()<0 or self.table.isRowHidden(self.table.currentRow()):
            self.table.selectRow(first)
        self.table.viewport().update()
        # Highlight colors don't change line wrapping.
        self.refresh()

    def rematch(self):
        self.timer.stop()
        if self.busy:
            return
        self.level_help()
        self.flush_reviews()
        self.uncertain.setChecked(False)
        policy = self.policy()
        for t in self.tracks:
            if t.words is not None:
                t.rematch(policy.entries(),policy)
                t.revision += 1
                t.status = f'{len(t.hits)} matches'
                self.show_track(t)
        self.review()
        self.message.setText('Word list ready.' if not self.tracks and self.entries().strip() else 'Matches updated.' if self.entries().strip() else 'Enable a filter or add a word.')

    def edit_builtin(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('Profanity filter')
        dialog.resize(760,580)
        box = column(dialog,18)
        box.addWidget(label('Language groups','bold'))
        box.addWidget(label('Move a word between columns to change its level. Use one word or phrase per line. List entries stay masked in review when masking is on.','sub',True))
        def editors(fields,stretch):
            grid = QHBoxLayout()
            result = []
            for title,hint in fields:
                layout = QVBoxLayout()
                layout.addWidget(label(title,'bold'))
                layout.addWidget(label(hint,'small',True))
                edit = QPlainTextEdit()
                edit.setMinimumHeight(62)
                layout.addWidget(edit)
                result.append(edit)
                grid.addLayout(layout,1)
            box.addLayout(grid,stretch)
            return result
        groups = editors([('Mild','Full list only'),('Moderate','Balanced and Full list'),
                          ('Strong','Every active level')],2)
        def fill(policy):
            for edit,terms in zip(groups,policy.groups().values()):
                edit.setPlainText('\n'.join(terms))
        fill(self.policy())
        box.addWidget(button('Restore default groups',lambda:fill(Policy(a.DEFAULTS,'')),'link'))
        allowed,ask = editors([('Always allow','Exclude exact list entries at every level.'),
                               ('Review every use','Ask for a decision on these active entries.')],1)
        allowed.setPlainText(self.allowed)
        ask.setPlainText(self.ask_words)
        box.addWidget(label('Custom words bypass level and allow rules. Longer phrases are separate entries.','sub',True))
        buttons = QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        def save_groups():
            seen = set()
            for edit in groups:
                terms = lines(edit.toPlainText())
                common = seen.intersection(terms)
                if common:
                    QMessageBox.warning(dialog,'Duplicate entry','Use only one group for '+terms[sorted(common)[0]]+'.')
                    return
                seen.update(terms)
            dialog.accept()
        buttons.accepted.connect(save_groups)
        buttons.rejected.connect(dialog.reject)
        box.addWidget(buttons)
        if dialog.exec():
            self.builtins = '\n'.join(edit.toPlainText() for edit in groups)
            self.mild,self.moderate = (frozenset(lines(edit.toPlainText())) for edit in groups[:2])
            self.allowed,self.ask_words = allowed.toPlainText(),ask.toPlainText()
            self.profanity = a.phrase_tree(self.builtins)
            self.rematch()

    def import_txt(self):
        name,_ = QFileDialog.getOpenFileName(self,'Add words from text file','','Word lists (*.txt)')
        if name:
            try:
                self.custom.appendPlainText(Path(name).read_text(encoding='utf-8-sig').strip())
            except (OSError,UnicodeError) as exc:
                QMessageBox.warning(self,'Use a UTF-8 text file',str(exc))

    def edit_method(self):
        return {SKIP:'Cut',MUTE:'Mute'}.get(self.outkind.currentText(),self.mode.currentText())

    def mode_hint(self):
        copy = self.outkind.currentText()==COPY
        recipe = self.outkind.currentText()==RECIPE
        self.method_label.setVisible(copy or recipe)
        self.mode.setVisible(copy or recipe)
        self.fast.setVisible(copy)
        if recipe:
            text = 'One JSON file with edits and original playback times. Cut becomes Skip. No media or transcript.'
        elif copy:
            text = {'Cut':'Shortens audio and adjusts chapters. Use a skip map for movies.',
                    'Mute':'Silences matches and keeps the timing.',
                    'Beep':'Replaces speech with an 880 Hz tone.'}[self.mode.currentText()]
        else:
            action = 'skip' if self.outkind.currentText()==SKIP else 'mute'
            text = f'Saves {action} times as EDL, SRT and JSON. No media is re-encoded.'
        self.mode_desc.setText(text)
        self.track_options(self.current())

    def track_options(self,t):
        movie = bool(t and t.path.suffix.lower() in a.MOVIES)
        self.movie_panel.setVisible(movie)
        if not movie:
            return
        box = self.soundtrack
        box.blockSignals(True)
        box.clear()
        if not t.choices:
            box.addItem('Track information unavailable' if t.error else 'Reading audio tracks…')
        for i,s in enumerate(t.choices):
            tags = s.get('tags',{})
            disp = s.get('disposition',{})
            title = tags.get('title') or tags.get('handler_name','')
            if title in ('SoundHandler','Sound Media Handler'):
                title = ''
            if disp.get('comment'):
                title = 'Commentary  '+title
            fmt = s['codec_name'].upper()
            if s.get('profile') and s['profile'].upper()!=fmt:
                fmt = s['profile'] if s['profile'].upper().startswith(fmt) else fmt+' '+s['profile']
            details = [str(i+1),tags.get('language','und').upper(),fmt,
                       s.get('channel_layout') or str(s.get('channels','?'))+' ch',self.safe(title)]
            if disp.get('default'):
                details.append('Default')
            box.addItem('  ·  '.join(x for x in details if x))
            box.setItemData(i,box.itemText(i),Qt.ToolTipRole)
        if t.choices:
            box.setCurrentIndex(t.audio)
        box.setToolTip(box.currentText())
        box.blockSignals(False)
        if self.outkind.currentText()!=COPY:
            tip = 'Map times follow the selected track on the original movie timeline.'
        elif self.mode.currentText()=='Cut':
            tip = 'Movie cuts require a skip map. Choose Mute or Beep for a clean copy.'
        else:
            tip = 'The edited track becomes the default. Other tracks and subtitles stay unfiltered.'
        self.track_info.setText(tip)

    def choose_track(self,n):
        t = self.current()
        if self.busy or not t or not 0<=n<len(t.choices) or n==t.audio:
            return
        if not self.flush_reviews():
            self.track_options(t)
            return
        t.audio = n
        t.history.clear()
        t.saved_rows = {}
        t.saved_export = None
        t.words,t.index,t.hits,t.meta = None,[],[],{}
        t.sig = t.error = ''
        t.output = None
        t.status = f'Track {n+1} selected'
        self.show_track(t)
        self.review()
        self.start_scan([t],True)

    def start_scan(self,tracks,selected=False):
        scan = MediaScan(tracks,MODELS[self.model.currentText()],selected)
        self.scans.add(scan)
        scan.result.connect(self.scanned)
        scan.finished.connect(self.scan_finished)
        self.message.setText('Checking for saved work…')
        self.refresh()
        scan.start()

    def scanned(self,t,result):
        if t not in self.tracks:
            return
        if isinstance(result,str):
            t.status,t.error = 'Failed',result
        else:
            t.audio,t.choices = result['audio'],result['tracks']
            cached = result.pop('_review',None)
            t.status = 'Resume analysis' if result.pop('_partial',False) else 'Ready to analyze'
            t.meta = result
            if cached:
                t.needs_analysis = False
                t.sig,t.words,t.index,t.saved_rows = cached
                t.model,t.runtime = self.sender().model,'Cached'
                policy = self.policy()
                t.rematch(policy.entries(),policy)
                t.status = 'Review restored' if t.saved_rows else f'Cached · {len(t.hits)} matches'
        self.show_track(t)
        if self.current() is t:
            self.review()

    def scan_finished(self):
        scan = self.sender()
        self.scans.discard(scan)
        scan.deleteLater()
        self.refresh()
        if not self.scans:
            cached = sum(t.words is not None for t in self.tracks)
            count = len(self.tracks)-cached
            if self.current() and self.current().words is None:
                self.review()
            self.message.setText('Use Current file to export a ready file now, or analyze the remaining files.' if count and cached else
                                 f'{count} to analyze' if count else
                                 'Review checked edits, then export.' if cached else 'Add files to start.')
        if self.closing and not self.scans:
            self.close()

    def output_dir(self):
        folder = QFileDialog.getExistingDirectory(self,'Save clean files here',self.dest.text())
        if folder:
            self.dest.setText(folder)
            self.dest.setToolTip(folder)

    def reset_folder(self):
        self.dest.clear()
        self.dest.setToolTip('')

    def open_output(self):
        if self.current() and self.current().output:
            subprocess.Popen(['explorer.exe','/select,',str(self.current().output)])

    def pick_files(self):
        paths,_ = QFileDialog.getOpenFileNames(self,'Choose media','','Media (*.m4a *.m4b *.mp3 *.aac *.ogg *.mkv *.mp4 *.m4v);;Movies (*.mkv *.mp4 *.m4v);;Audio (*.m4a *.m4b *.mp3 *.aac *.ogg)')
        self.add_paths(paths)

    def pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self,'Add media from folder')
        if folder:
            self.add_paths([folder])

    def dragEnterEvent(self,event):
        if not self.busy and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self,event):
        if not self.busy:
            self.add_paths([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])
            event.acceptProposedAction()

    def add_paths(self,paths):
        if self.busy or not paths:
            return
        seen = {t.path for t in self.tracks}
        added = 0
        opening = []
        for raw in paths:
            p = Path(raw).resolve()
            try:
                folder = p.is_dir()
                for path in sorted(p.iterdir()) if folder else [p]:
                    if path in seen or path.suffix.lower() not in a.SUPPORTED or not path.is_file():
                        continue
                    if folder and (path.stem.endswith(' - clean') or ' - clean (' in path.stem):
                        continue
                    seen.add(path)
                    item = QListWidgetItem()
                    item.setSizeHint(QSize(180,63))
                    track = Track(path)
                    opening.append(track)
                    track.status = 'Opening…'
                    self.tracks.append(track)
                    self.queue.addItem(item)
                    self.show_track(track)
                    added += 1
            except OSError as exc:
                QMessageBox.warning(self,'Cannot open folder',str(exc))
        if opening:
            self.start_scan(opening)
        if self.queue.currentRow()<0 and self.tracks:
            self.queue.setCurrentRow(0)
        self.refresh()
        if not added:
            self.message.setText('No new supported files found.')

    def clear_queue(self):
        if not self.flush_reviews():
            return
        self.tracks.clear()
        self.scope.setCurrentIndex(0)
        self.queue.clear()
        self.review()
        self.message.setText('Add files to start.')

    def remove_selected(self):
        if not self.flush_reviews():
            return
        i = self.queue.currentRow()
        if i>=0:
            self.tracks.pop(i)
            self.queue.takeItem(i)
            if len(self.tracks)<2:
                self.scope.setCurrentIndex(0)
            self.review()
            self.message.setText(f'{len(self.tracks)} in queue.')

    def launch(self,analyze):
        if self.busy or self.scans:
            return
        if self.timer.isActive():
            self.rematch()
        if not self.flush_reviews():
            return
        scoped = self.scoped()
        missing = [t for t in scoped if self.needs_scan(t)]
        if analyze:
            tracks = missing or scoped
        else:
            if missing or self.next_review():
                return
            tracks,_ = self.export_plan()
        opts = Settings(MODELS[self.model.currentText()],self.device.currentText(),
                        self.entries(),self.edit_method(),self.pad.value()/1000,
                        self.dest.text(),bool(analyze and missing and self.auto.isChecked()),self.outkind.currentText(),self.fast.isChecked(),
                        self.fit_custom.isChecked(),self.builtins,self.policy())
        if not tracks or not opts.entries.strip():
            return
        if ((not analyze or opts.automatic) and opts.output==COPY and opts.mode=='Cut'
                and any(t.path.suffix.lower() in a.MOVIES for t in tracks)):
            self.message.setText('For movies, choose Mute, Beep or Skip map.')
            return
        self.persist()
        self.busy = True
        self.fractions = {t:0 for t in tracks}
        self.saved = self.failed = self.skipped = 0
        self.numbered_maps = False
        self.started = time.monotonic()
        self.progress.setValue(0)
        self.cancel.setEnabled(True)
        self.wave.stop()
        for t in tracks:
            t.error = ''
            t.status = 'Queued'
            self.show_track(t)
        self.refresh()
        self.worker = Batch(tracks,opts,analyze,self.engine)
        self.worker.event.connect(self.receive)
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def receive(self,t,kind,data):
        doing_both = self.worker.analyze and self.worker.opts.automatic
        if kind=='progress':
            title,pct = data
            t.status = title+(f'  {pct:.0%}' if pct else '')
            if doing_both:
                pct = .6+.4*pct if title=='Exporting' else .6*pct
            self.fractions[t] = pct
        else:
            self.fractions[t] = 1
            if kind=='ready':
                if t.hits!=data[3]:
                    t.revision += 1
                if (t.sig,t.model)!=(data[4],data[5]):
                    t.history.clear()
                    t.output = t.saved_export = None
                t.meta,t.words,t.index,t.hits,t.sig,t.model,t.runtime,t.saved_rows = data
                t.needs_analysis = False
                self.dirty.add(t)
                t.status = f'{len(t.hits)} matches'
                if doing_both:
                    self.fractions[t] = .6
            if kind=='saved':
                self.saved += 1
                t.output = data
                t.saved_export = self.export_key(t)
                t.status = ('Saved  ·  '+str(sum(h.enabled for h in t.hits))+' edits'
                            if self.worker.opts.output==COPY else self.worker.opts.output+' saved')
                if self.worker.opts.output in (MUTE,SKIP) and data.name!=t.path.stem+'.hushcut.srt':
                    self.numbered_maps = True
                    t.status = 'Numbered map saved'
            if kind=='review':
                t.status = 'Needs review'
            if kind=='skip':
                self.skipped += 1
                t.status = 'Skipped  ·  no edits'
            if kind in ('analysis_error','error'):
                if kind=='analysis_error' or 'changed on disk' in data:
                    t.needs_analysis = True
                self.failed += 1
                t.status = 'Failed'
                t.error = data
            if kind=='cancel':
                t.status = 'Canceled'
            if t is self.current() and kind in ('ready','analysis_error','error','cancel'):
                self.review()
        self.show_track(t)
        if t is self.current() and t.words is None:
            self.prompt.setText(t.status)
        self.progress.setValue(int(1000*sum(self.fractions.values())/len(self.fractions)))
        if not self.worker.stop.is_set():
            self.message.setText(f'File {self.tracks.index(t)+1}   •   {t.status}')

    def cancel_work(self):
        if self.busy:
            self.worker.stop.set()
            self.cancel.setEnabled(False)
            self.message.setText('Stopping after current operation…')

    def finished(self):
        self.busy = False
        self.auto.setChecked(False)
        elapsed = time.monotonic()-self.started
        msg = []
        if self.worker.stop.is_set():
            msg.append('Canceled')
        if self.worker.analyze:
            msg.append(f'{sum(len(t.hits) for t in self.worker.tracks if not t.error)} matches')
        if self.saved:
            msg.append(f'{self.saved} saved')
        if self.skipped:
            msg.append(f'{self.skipped} skipped')
        if self.failed:
            msg.append(f'{self.failed} failed')
        waiting = sum(h.pending for t in self.scoped() for h in t.hits)
        if waiting:
            msg.append(f'{waiting} to review')
        msg.append(f'{elapsed:.1f} s')
        self.message.setText('   •   '.join(msg))
        if self.numbered_maps:
            self.message.setText('   •   '.join(msg)+'   •   New map numbered. Players may use the older EDL.')
        self.flush_reviews()
        self.refresh()
        if self.closing:
            self.close()

    def closeEvent(self,event):
        if self.scans:
            self.closing = True
            for scan in self.scans:
                scan.requestInterruption()
            event.ignore()
            return
        if self.busy:
            self.closing = True
            self.cancel_work()
            event.ignore()
            return
        if not self.flush_reviews():
            if QMessageBox.question(self,'Unsaved review','The review could not be saved. Close anyway?',
                                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
                self.closing = False
                event.ignore()
                return
        self.persist()
        self.wave.close_player()
        event.accept()

def application():
    app = QApplication(sys.argv)
    app.setApplicationVersion(VERSION)
    app.setStyle('Fusion')
    QDir.addSearchPath('art',str(HERE))
    set_theme('Harbor')
    return app

if __name__=='__main__':
    app = application()
    window = Window()
    window.show()
    window.add_paths(sys.argv[1:])
    sys.exit(app.exec())
