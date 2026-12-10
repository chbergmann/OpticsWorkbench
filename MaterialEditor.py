# -*- coding: utf-8 -*-

__title__ = 'MaterialEditor'
__author__ = 'Christian Bergmann'
__license__ = 'LGPL 3.0'
__doc__ = 'Create, edit, rename and delete the refractive materials of the Optics workbench'

import os
import math
import FreeCAD
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide.QtCore import QT_TRANSLATE_NOOP
import OpticalObject

translate = FreeCAD.Qt.translate
_icondir_ = os.path.join(os.path.dirname(__file__), 'icons')

CUSTOM = '?'
LINE_F, LINE_D, LINE_C = 486.13, 587.56, 656.27
VISIBLE = (380.0, 780.0)

# How the C coefficients are shown / typed. The workbench stores C in nm².
C_UNITS = [
    ('nm2', 'nm²  (as stored by the workbench)'),
    ('um2', 'µm²  (SCHOTT, CDGM, Ohara, Zemax; refractiveindex.info formula 2)'),
    ('lambda_um', 'λᵢ in µm, C = λᵢ²  (refractiveindex.info formula 1, Malitson)'),
]


def c_to_display(c_nm2, unit):
    if unit == 'um2':
        return c_nm2 / 1e6
    if unit == 'lambda_um':
        return math.copysign(math.sqrt(abs(c_nm2)) / 1000.0, c_nm2)
    return c_nm2


def c_from_display(value, unit):
    if unit == 'um2':
        return value * 1e6
    if unit == 'lambda_um':
        return math.copysign((value * 1000.0) ** 2, value)
    return value


def fmt(x):
    return '%.12g' % x


def parse_float(text):
    text = text.strip().replace(',', '.').replace('−', '-')
    if not text:
        raise ValueError('empty')
    return float(text)


def index_or_none(sellmeier, wavelength):
    '''n at wavelength (nm), or None if undefined (on a pole or n² <= 0)'''
    k = len(sellmeier) // 2
    l2 = wavelength ** 2
    try:
        n2 = 1 + sum(b * l2 / (l2 - c) for b, c in zip(sellmeier[:k], sellmeier[k:]))
    except ZeroDivisionError:
        return None
    return math.sqrt(n2) if n2 > 0 else None


def check_coefficients(sellmeier):
    '''List of human readable problems with a coefficient set'''
    problems = []
    k = len(sellmeier) // 2
    for i, (b, c) in enumerate(zip(sellmeier[:k], sellmeier[k:]), 1):
        if c > 0:
            pole = math.sqrt(c)
            if VISIBLE[0] <= pole <= VISIBLE[1] and b != 0:
                problems.append(translate('Material', 'Term %d has its resonance (pole) at %.0f nm, inside the visible range: '
                                          'n is undefined there. Check the unit of C%d.') % (i, pole, i))
        if c < 0:
            problems.append(translate('Material', 'C%d is negative: not physical for a Sellmeier term.') % i)
        if b < 0:
            problems.append(translate('Material', 'B%d is negative: not physical for a Sellmeier term.') % i)
    bad = [w for w in range(int(VISIBLE[0]), int(VISIBLE[1]) + 1, 5) if index_or_none(sellmeier, w) is None]
    if bad:
        problems.append(translate('Material', 'n is undefined between %d and %d nm.') % (bad[0], bad[-1]))
    return problems


HELP_KEY = translate('Material', '''
<p><b>Sellmeier equation</b> (λ = vacuum wavelength of the ray in nm, its <i>Wavelength</i> property):<br>
&nbsp;&nbsp;&nbsp;n²(λ) = 1 + Σ<sub>i</sub> B<sub>i</sub> · λ² / (λ² − C<sub>i</sub>)</p>
<table cellspacing="4">
<tr><td valign="top"><b>B<sub>i</sub></b></td><td>Strength of absorption resonance i. Dimensionless. Optical glasses typically
have B₁ ≈ 1–1.9, B₂ ≈ 0.1–0.6, B₃ ≈ 0.9–2.3.</td></tr>
<tr><td valign="top"><b>C<sub>i</sub></b></td><td>Square of the wavelength λ<sub>i</sub> of resonance i (C<sub>i</sub> = λ<sub>i</sub>²).
UV resonances (λ<sub>i</sub> ≈ 50–270 nm, C ≈ 2500–70000&nbsp;nm² = 0.0025–0.07 µm²) make n fall with
wavelength; an infrared resonance (λ<sub>i</sub> ≈ 10 µm, C ≈ 10⁸ nm² = 100 µm²) bends the curve in the near IR.</td></tr>
<tr><td valign="top"><b>Units</b></td><td>The workbench stores C in nm². Glass catalogs (SCHOTT, CDGM, Ohara, Hikari, Zemax)
and refractiveindex.info “formula 2” give C in µm². Malitson and refractiveindex.info “formula 1” give λ<sub>i</sub> in µm.
Pick the matching <i>C unit</i> and type the numbers as printed: they are converted.</td></tr>
<tr><td valign="top"><b>Terms</b></td><td>Any number of terms. Most glasses use 3, water uses 4, many polymers 1.</td></tr>
<tr><td valign="top"><b>Constant n</b></td><td>One term with B₁ = n² − 1 and C₁ = 0 (use <i>Constant index…</i>).</td></tr>
<tr><td valign="top"><b>Pole</b></td><td>n is undefined at λ = √C<sub>i</sub>. Keep every pole outside the wavelengths you trace.</td></tr>
<tr><td valign="top"><b>Check</b></td><td>Compare n<sub>d</sub> and the Abbe number v<sub>d</sub> = (n<sub>d</sub> − 1)/(n<sub>F</sub> − n<sub>C</sub>)
with the data sheet (F 486.13 nm, d 587.56 nm, C 656.27 nm).</td></tr>
</table>''')


class DispersionPlot(QtWidgets.QWidget):
    '''Small plot of n(λ) over the visible range with a spectrum strip'''

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sellmeier = []
        self.setMinimumHeight(140)

    def setCoefficients(self, sellmeier):
        self.sellmeier = list(sellmeier)
        self.update()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        left, right, top, bottom = 52, 8, 8, 30
        pw, ph = w - left - right, h - top - bottom
        pal = self.palette()
        p.fillRect(self.rect(), pal.color(QtGui.QPalette.ColorRole.Base))
        p.setPen(pal.color(QtGui.QPalette.ColorRole.Text))
        if pw < 10 or ph < 10:
            return
        wls = [VISIBLE[0] + (VISIBLE[1] - VISIBLE[0]) * i / 200 for i in range(201)]
        ns = [index_or_none(self.sellmeier, wl) if OpticalObject.hasSellmeier(self.sellmeier) else None for wl in wls]
        valid = [n for n in ns if n is not None]
        # spectrum strip
        try:
            from wavelength_to_rgb.gentable import wavelen2rgb
            for i in range(pw):
                wl = VISIBLE[0] + (VISIBLE[1] - VISIBLE[0]) * i / pw
                try:
                    r, g, b = wavelen2rgb(wl)
                except ValueError:
                    r, g, b = 0, 0, 0
                p.setPen(QtGui.QColor(int(r), int(g), int(b)))
                p.drawLine(left + i, h - bottom + 4, left + i, h - bottom + 10)
        except Exception:
            pass
        p.setPen(pal.color(QtGui.QPalette.ColorRole.Text))
        p.drawRect(left, top, pw, ph)
        p.drawText(left, h - 4, '%d nm' % VISIBLE[0])
        p.drawText(left + pw - 46, h - 4, '%d nm' % VISIBLE[1])
        if not valid:
            p.drawText(left + 10, top + ph // 2, translate('Material', 'n undefined'))
            return
        nmin, nmax = min(valid), max(valid)
        if nmax - nmin < 1e-4:
            nmin, nmax = nmin - 5e-5, nmax + 5e-5
        p.drawText(2, top + 12, '%.4f' % nmax)
        p.drawText(2, top + ph, '%.4f' % nmin)
        # d line marker
        xd = left + pw * (LINE_D - VISIBLE[0]) / (VISIBLE[1] - VISIBLE[0])
        p.setPen(QtGui.QPen(QtGui.QColor(150, 150, 150), 1, QtCore.Qt.PenStyle.DashLine))
        p.drawLine(int(xd), top, int(xd), top + ph)
        p.setPen(QtGui.QPen(QtGui.QColor(30, 110, 200), 2))
        last = None
        for wl, n in zip(wls, ns):
            if n is None:
                last = None
                continue
            x = left + pw * (wl - VISIBLE[0]) / (VISIBLE[1] - VISIBLE[0])
            y = top + ph * (nmax - n) / (nmax - nmin)
            if last:
                p.drawLine(QtCore.QPointF(*last), QtCore.QPointF(x, y))
            last = (x, y)


class MaterialManager(QtWidgets.QDialog):
    '''Dialog to create, edit, duplicate, rename and delete refractive materials,
    and to apply a material or custom coefficients to lenses / gratings / dichroics.'''

    def __init__(self, targets=None, parent=None):
        super().__init__(parent)
        self.targets = [t for t in (targets or []) if OpticalObject.isMaterialObject(t)]
        self.builtin = OpticalObject.getBuiltinMaterials()
        self.user = OpticalObject.getUserMaterials()
        self.custom = None          # coefficients of the target's own '?' material
        self.current = None         # name shown in the editor ('' for a new, unsaved material)
        self.dirty = False
        self.loading = False
        self.editable = False
        self.unit = 'um2'
        self.setWindowTitle(translate('Material', 'Optical materials'))
        self.resize(1000, 720)
        self.buildUi()
        if self.targets and self.targets[0].Material == CUSTOM and OpticalObject.hasSellmeier(self.targets[0].Sellmeier):
            self.custom = list(self.targets[0].Sellmeier)
        self.fillList()
        first = self.targets[0].Material if self.targets else None
        if first == CUSTOM and self.custom:
            self.selectName(self.customKey())
        elif first:
            self.selectName(first)
        else:
            self.list.setCurrentRow(0)

    # ------------------------------------------------------------------ ui
    def buildUi(self):
        main = QtWidgets.QHBoxLayout(self)

        left = QtWidgets.QVBoxLayout()
        self.filter = QtWidgets.QLineEdit()
        self.filter.setPlaceholderText(translate('Material', 'Filter materials…'))
        self.filter.textChanged.connect(self.fillList)
        left.addWidget(self.filter)
        self.list = QtWidgets.QListWidget()
        self.list.currentItemChanged.connect(self.onItemChanged)
        left.addWidget(self.list, 1)
        row = QtWidgets.QHBoxLayout()
        self.btnNew = QtWidgets.QPushButton(translate('Material', 'New'))
        self.btnNew.setToolTip(translate('Material', 'Create a new material'))
        self.btnDup = QtWidgets.QPushButton(translate('Material', 'Duplicate'))
        self.btnDup.setToolTip(translate('Material', 'Copy the selected material into a new, editable material'))
        self.btnDel = QtWidgets.QPushButton(translate('Material', 'Delete'))
        self.btnDel.setToolTip(translate('Material', 'Delete the selected user material. Lenses using it keep their coefficients'))
        for b, f in ((self.btnNew, self.newMaterial), (self.btnDup, self.duplicateMaterial), (self.btnDel, self.deleteMaterial)):
            b.clicked.connect(f)
            row.addWidget(b)
        left.addLayout(row)
        legend = QtWidgets.QLabel(translate('Material', '<i>Italic</i>: built-in (read only, use Duplicate to edit)'))
        legend.setWordWrap(True)
        left.addWidget(legend)
        main.addLayout(left, 2)

        right = QtWidgets.QVBoxLayout()
        form = QtWidgets.QFormLayout()
        self.name = QtWidgets.QLineEdit()
        self.name.textEdited.connect(self.markDirty)
        self.source = QtWidgets.QLineEdit()
        self.source.setPlaceholderText(translate('Material', 'e.g. SCHOTT data sheet 2017, or your measurement'))
        self.source.textEdited.connect(self.markDirty)
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        form.addRow(translate('Material', 'Name'), self.name)
        form.addRow(translate('Material', 'Source / notes'), self.source)
        form.addRow('', self.status)
        right.addLayout(form)

        grp = QtWidgets.QGroupBox(translate('Material', 'Sellmeier coefficients'))
        g = QtWidgets.QVBoxLayout(grp)
        urow = QtWidgets.QHBoxLayout()
        urow.addWidget(QtWidgets.QLabel(translate('Material', 'C unit')))
        self.unitBox = QtWidgets.QComboBox()
        for key, label in C_UNITS:
            self.unitBox.addItem(label, key)
        self.unitBox.setCurrentIndex([k for k, _ in C_UNITS].index(self.unit))
        self.unitBox.setToolTip(translate('Material', 'Unit in which the C coefficients are shown and typed. '
                                          'Values are converted; the workbench always stores nm²'))
        self.unitBox.currentIndexChanged.connect(self.onUnitChanged)
        urow.addWidget(self.unitBox, 1)
        g.addLayout(urow)
        self.table = QtWidgets.QTableWidget(0, 2)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.table.itemChanged.connect(self.onCellChanged)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.setMinimumHeight(26 * 4 + 30)
        self.table.currentCellChanged.connect(lambda r, c, pr, pc: self.showCellHelp(r, c))
        g.addWidget(self.table)
        brow = QtWidgets.QHBoxLayout()
        self.btnAdd = QtWidgets.QPushButton(translate('Material', 'Add term'))
        self.btnAdd.clicked.connect(self.addTerm)
        self.btnRemove = QtWidgets.QPushButton(translate('Material', 'Remove term'))
        self.btnRemove.clicked.connect(self.removeTerm)
        self.btnConst = QtWidgets.QPushButton(translate('Material', 'Constant index…'))
        self.btnConst.setToolTip(translate('Material', 'Replace the coefficients by a wavelength independent index n (B₁ = n² − 1, C₁ = 0)'))
        self.btnConst.clicked.connect(self.constantIndex)
        for b in (self.btnAdd, self.btnRemove, self.btnConst):
            brow.addWidget(b)
        brow.addStretch(1)
        g.addLayout(brow)
        self.cellHelp = QtWidgets.QLabel()
        self.cellHelp.setWordWrap(True)
        self.cellHelp.setStyleSheet('QLabel { background: palette(alternate-base); padding: 4px; }')
        g.addWidget(self.cellHelp)
        self.warnings = QtWidgets.QLabel()
        self.warnings.setWordWrap(True)
        self.warnings.setStyleSheet('QLabel { color: #b00020; }')
        g.addWidget(self.warnings)
        right.addWidget(grp, 3)

        tabs = QtWidgets.QTabWidget()
        prev = QtWidgets.QWidget()
        pv = QtWidgets.QVBoxLayout(prev)
        self.values = QtWidgets.QLabel()
        pv.addWidget(self.values)
        wrow = QtWidgets.QHBoxLayout()
        wrow.addWidget(QtWidgets.QLabel(translate('Material', 'n at')))
        self.wl = QtWidgets.QDoubleSpinBox()
        self.wl.setRange(100, 20000)
        self.wl.setDecimals(1)
        self.wl.setSuffix(' nm')
        self.wl.setValue(632.8)
        self.wl.valueChanged.connect(self.updatePreview)
        wrow.addWidget(self.wl)
        self.wlValue = QtWidgets.QLabel()
        wrow.addWidget(self.wlValue, 1)
        pv.addLayout(wrow)
        self.plot = DispersionPlot()
        pv.addWidget(self.plot, 1)
        tabs.addTab(prev, translate('Material', 'Preview'))
        helpBox = QtWidgets.QTextBrowser()
        helpBox.setHtml(HELP_KEY)
        tabs.addTab(helpBox, translate('Material', 'Help key: Sellmeier coefficients'))
        self.tabs = tabs
        right.addWidget(tabs, 3)

        bottom = QtWidgets.QHBoxLayout()
        self.updateUsers = QtWidgets.QCheckBox(translate('Material', 'Update lenses that use this material'))
        self.updateUsers.setChecked(True)
        self.updateUsers.setToolTip(translate('Material', 'When you save changed coefficients, copy them into the lenses, '
                                              'gratings and dichroics of the open documents that use this material'))
        bottom.addWidget(self.updateUsers)
        bottom.addStretch(1)
        self.btnApply = QtWidgets.QPushButton()
        self.btnApply.clicked.connect(self.applyToTargets)
        self.btnApply.setVisible(bool(self.targets))
        if self.targets:
            labels = ', '.join(t.Label for t in self.targets[:3]) + (' …' if len(self.targets) > 3 else '')
            self.btnApply.setText(translate('Material', 'Apply to %s') % labels)
            self.btnApply.setToolTip(translate('Material', 'Give the selected object(s) the coefficients shown here'))
        self.btnRevert = QtWidgets.QPushButton(translate('Material', 'Revert'))
        self.btnRevert.clicked.connect(self.revert)
        self.btnSave = QtWidgets.QPushButton(translate('Material', 'Save'))
        self.btnSave.clicked.connect(self.save)
        self.btnClose = QtWidgets.QPushButton(translate('Material', 'Close'))
        self.btnClose.clicked.connect(self.close)
        for b in (self.btnApply, self.btnRevert, self.btnSave, self.btnClose):
            bottom.addWidget(b)
        right.addLayout(bottom)
        main.addLayout(right, 5)

    # ------------------------------------------------------------------ list
    def customKey(self):
        return '%s (%s)' % (translate('Material', 'custom coefficients of'), self.targets[0].Label)

    def allNames(self):
        names = [n for n in self.builtin if n != CUSTOM] + [n for n in self.user if n not in self.builtin]
        if self.custom:
            names.insert(0, self.customKey())
        return names

    def kind(self, name):
        if self.custom and name == self.customKey():
            return 'custom'
        if name in self.builtin:
            return 'builtin'
        if name in self.user:
            return 'user'
        return 'new'

    def fillList(self, *args):
        keep = self.current
        text = self.filter.text().strip().lower()
        self.list.blockSignals(True)
        self.list.clear()
        for name in self.allNames():
            if text and text not in name.lower():
                continue
            item = QtWidgets.QListWidgetItem(name)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, name)
            if self.kind(name) == 'builtin':
                f = item.font()
                f.setItalic(True)
                item.setFont(f)
                item.setToolTip(translate('Material', 'Built-in material (read only). Use Duplicate to make an editable copy'))
            elif self.kind(name) == 'custom':
                f = item.font()
                f.setBold(True)
                item.setFont(f)
                item.setToolTip(translate('Material', 'Coefficients stored only in this object (Material "?")'))
            self.list.addItem(item)
        self.list.blockSignals(False)
        if keep:
            self.selectName(keep, silent=True)

    def selectName(self, name, silent=False):
        for i in range(self.list.count()):
            if self.list.item(i).data(QtCore.Qt.ItemDataRole.UserRole) == name:
                if silent:
                    self.list.blockSignals(True)
                self.list.setCurrentRow(i)
                self.list.blockSignals(False)
                return True
        return False

    def onItemChanged(self, item, previous):
        if item is None:
            return
        name = item.data(QtCore.Qt.ItemDataRole.UserRole)
        if name == self.current:
            return
        if self.dirty and not self.confirmDiscard():
            self.selectName(self.current, silent=True)
            return
        self.load(name)

    def confirmDiscard(self):
        answer = QtWidgets.QMessageBox.question(
            self, translate('Material', 'Unsaved changes'),
            translate('Material', 'Discard the changes to "%s"?') % (self.current or translate('Material', 'new material')))
        return answer == QtWidgets.QMessageBox.StandardButton.Yes

    # ------------------------------------------------------------------ editor
    def coefficientsOf(self, name):
        kind = self.kind(name)
        if kind == 'builtin':
            return list(self.builtin[name]), ''
        if kind == 'user':
            return list(self.user[name]['sellmeier']), self.user[name].get('source', '')
        if kind == 'custom':
            return list(self.custom), ''
        return [0.0, 0.0], ''

    def load(self, name, coeffs=None, source=None, editable=None):
        self.loading = True
        self.current = name
        kind = self.kind(name)
        stored, stored_source = self.coefficientsOf(name) if name else ([0.0, 0.0], '')
        coeffs = stored if coeffs is None else coeffs
        source = stored_source if source is None else source
        if editable is None:
            editable = kind != 'builtin'
        self.editable = editable
        self.name.setText(name if kind not in ('custom',) else '')
        self.name.setEnabled(editable and kind != 'custom')
        self.source.setText(source)
        self.source.setEnabled(editable and kind != 'custom')
        self.setTable(coeffs)
        for w in (self.btnAdd, self.btnRemove, self.btnConst):
            w.setEnabled(editable)
        self.btnDel.setEnabled(kind == 'user')
        self.btnDup.setEnabled(bool(name))
        if kind == 'builtin':
            self.status.setText(translate('Material', 'Built-in material: read only. Duplicate it to make an editable copy.'))
        elif kind == 'custom':
            self.status.setText(translate('Material', 'Custom coefficients stored only in %s. Edit and Apply, '
                                          'or Duplicate to save them as a material.') % self.targets[0].Label)
        elif kind == 'user':
            self.status.setText(translate('Material', 'Your material, saved in %s') % OpticalObject.userMaterialsPath())
        else:
            self.status.setText(translate('Material', 'New material: enter a name and the coefficients, then Save.'))
        self.loading = False
        self.dirty = kind == 'new'
        self.updateButtons()
        self.updatePreview()
        self.showCellHelp(0, 0)

    def setTable(self, coeffs):
        self.loading, was = True, self.loading
        k = len(coeffs) // 2
        self.table.blockSignals(True)
        self.table.setRowCount(k)
        unitLabel = self.unitBox.currentText().split('  ')[0]
        self.table.setHorizontalHeaderLabels(['B  (dimensionless)', 'C  [%s]' % unitLabel])
        for i in range(k):
            self.table.setVerticalHeaderItem(i, QtWidgets.QTableWidgetItem('%d' % (i + 1)))
            for col, value in ((0, coeffs[i]), (1, c_to_display(coeffs[k + i], self.unit))):
                item = QtWidgets.QTableWidgetItem(fmt(value))
                flags = QtCore.Qt.ItemFlag.ItemIsSelectable | QtCore.Qt.ItemFlag.ItemIsEnabled
                if self.editable:
                    flags |= QtCore.Qt.ItemFlag.ItemIsEditable
                item.setFlags(flags)
                item.setToolTip(self.cellHelpText(i, col, coeffs))
                self.table.setItem(i, col, item)
        self.table.blockSignals(False)
        self.loading = was

    def tableCoefficients(self):
        '''Coefficients from the table in workbench order [B.., C..] (C in nm²); raises ValueError'''
        bs, cs = [], []
        for i in range(self.table.rowCount()):
            bs.append(parse_float(self.table.item(i, 0).text()))
            cs.append(c_from_display(parse_float(self.table.item(i, 1).text()), self.unit))
        if not bs:
            raise ValueError(translate('Material', 'at least one term is needed'))
        return bs + cs

    def onCellChanged(self, item):
        if self.loading:
            return
        try:
            parse_float(item.text())
            item.setBackground(QtGui.QBrush())
        except ValueError:
            item.setBackground(QtGui.QColor(255, 200, 200))
        self.markDirty()
        self.updatePreview()
        self.showCellHelp(item.row(), item.column())

    def onUnitChanged(self, index):
        try:
            coeffs = self.tableCoefficients()
        except ValueError:
            coeffs = None
        self.unit = self.unitBox.itemData(index)
        if coeffs is not None:
            self.setTable(coeffs)
        self.showCellHelp(max(self.table.currentRow(), 0), max(self.table.currentColumn(), 0))

    def addTerm(self):
        try:
            coeffs = self.tableCoefficients()
        except ValueError:
            return self.warn(translate('Material', 'Fix the red cells first.'))
        k = len(coeffs) // 2
        coeffs = coeffs[:k] + [0.0] + coeffs[k:] + [0.0]
        self.setTable(coeffs)
        self.table.setCurrentCell(k, 0)
        self.markDirty()
        self.updatePreview()

    def removeTerm(self):
        row = self.table.currentRow()
        if row < 0:
            row = self.table.rowCount() - 1
        if self.table.rowCount() <= 1:
            return self.warn(translate('Material', 'A material needs at least one term.'))
        try:
            coeffs = self.tableCoefficients()
        except ValueError:
            return self.warn(translate('Material', 'Fix the red cells first.'))
        k = len(coeffs) // 2
        bs, cs = coeffs[:k], coeffs[k:]
        del bs[row], cs[row]
        self.setTable(bs + cs)
        self.markDirty()
        self.updatePreview()

    def constantIndex(self, value=None):
        if value is None:
            current = self.currentIndexAt(LINE_D) or 1.5
            value, ok = QtWidgets.QInputDialog.getDouble(
                self, translate('Material', 'Constant index'),
                translate('Material', 'Refractive index n (same for all wavelengths):'), current, 1.0, 5.0, 5)
            if not ok:
                return
        self.setTable([value * value - 1, 0.0])
        self.markDirty()
        self.updatePreview()

    def currentIndexAt(self, wl):
        try:
            return index_or_none(self.tableCoefficients(), wl)
        except ValueError:
            return None

    # ------------------------------------------------------------------ help
    def cellHelpText(self, row, col, coeffs=None):
        i = row + 1
        if col == 0:
            return translate('Material', 'B%d: strength of resonance %d (dimensionless). '
                             'Larger B%d raises n at all wavelengths.') % (i, i, i)
        text = translate('Material', 'C%d: square of the wavelength of resonance %d, C%d = λ%d². ') % (i, i, i, i)
        unitText = {'nm2': 'nm²', 'um2': 'µm² (1 µm² = 10⁶ nm²)',
                    'lambda_um': translate('Material', 'shown as λ%d in µm (squared and converted on entry)') % i}[self.unit]
        text += translate('Material', 'Unit: %s.') % unitText
        try:
            coeffs = coeffs if coeffs is not None else self.tableCoefficients()
            k = len(coeffs) // 2
            c = coeffs[k + row]
            if c > 0:
                lam = math.sqrt(c)
                where = ('UV' if lam < VISIBLE[0] else 'visible!' if lam <= VISIBLE[1] else 'IR')
                text += translate('Material', ' Now: λ%d = %s nm (%s).') % (i, '%.4g' % lam, where)
            elif c == 0:
                text += translate('Material', ' Now: 0, a wavelength independent contribution.')
        except (ValueError, IndexError):
            pass
        return text

    def showCellHelp(self, row, col):
        if row < 0 or self.table.rowCount() == 0:
            self.cellHelp.setText(translate('Material', 'Select a cell to see what the coefficient means.'))
            return
        self.cellHelp.setText(self.cellHelpText(row, max(col, 0)))

    # ------------------------------------------------------------------ preview
    def updatePreview(self, *args):
        try:
            coeffs = self.tableCoefficients()
        except ValueError:
            self.values.setText(translate('Material', 'Invalid number in the table'))
            self.plot.setCoefficients([])
            self.wlValue.setText('')
            return
        nF, nd, nC = (index_or_none(coeffs, w) for w in (LINE_F, LINE_D, LINE_C))

        def s(n):
            return '%.5f' % n if n is not None else '—'
        abbe = '—'
        if None not in (nF, nd, nC) and abs(nF - nC) > 1e-12:
            abbe = '%.2f' % ((nd - 1) / (nF - nC))
        elif None not in (nF, nd, nC):
            abbe = '∞'
        self.values.setText('n<sub>F</sub> (486.1 nm) = %s &nbsp;&nbsp; <b>n<sub>d</sub> (587.6 nm) = %s</b> &nbsp;&nbsp; '
                            'n<sub>C</sub> (656.3 nm) = %s &nbsp;&nbsp; Abbe v<sub>d</sub> = %s' % (s(nF), s(nd), s(nC), abbe))
        n = index_or_none(coeffs, self.wl.value())
        self.wlValue.setText('= ' + s(n))
        self.plot.setCoefficients(coeffs)
        self.warnings.setText('\n'.join(check_coefficients(coeffs)))

    # ------------------------------------------------------------------ actions
    def markDirty(self, *args):
        if self.loading:
            return
        self.dirty = True
        self.updateButtons()

    def updateButtons(self):
        kind = self.kind(self.current) if self.current is not None else 'new'
        self.btnSave.setEnabled(self.editable and kind != 'custom' and self.dirty)
        self.btnRevert.setEnabled(self.dirty and kind in ('user', 'custom'))

    def warn(self, text):
        QtWidgets.QMessageBox.warning(self, translate('Material', 'Optical materials'), text)

    def newMaterial(self):
        if self.dirty and not self.confirmDiscard():
            return
        self.list.clearSelection()
        self.load('', coeffs=[0.0, 0.0], source='', editable=True)
        self.name.setFocus()

    def duplicateMaterial(self):
        if not self.current:
            return
        try:
            coeffs = self.tableCoefficients()
        except ValueError:
            return self.warn(translate('Material', 'Fix the red cells first.'))
        base = self.current if self.kind(self.current) != 'custom' else 'custom'
        name = translate('Material', '%s copy') % base
        i = 2
        while name in self.builtin or name in self.user:
            name = translate('Material', '%s copy %d') % (base, i)
            i += 1
        source = self.source.text() or (translate('Material', 'copy of built-in %s') % base if self.kind(self.current) == 'builtin' else '')
        self.list.clearSelection()
        self.load('', coeffs=coeffs, source=source, editable=True)
        self.name.setText(name)
        self.markDirty()

    def validName(self, name, old):
        if not name:
            return translate('Material', 'Please enter a name.')
        if name == CUSTOM:
            return translate('Material', '"?" is reserved for custom coefficients.')
        if name in self.builtin:
            return translate('Material', '"%s" is a built-in material name.') % name
        if name in self.user and name != old:
            return translate('Material', 'A material "%s" already exists.') % name
        return None

    def save(self):
        old = self.current if self.kind(self.current) == 'user' else None
        name = self.name.text().strip()
        problem = self.validName(name, old)
        if problem:
            return self.warn(problem)
        try:
            coeffs = self.tableCoefficients()
        except ValueError:
            return self.warn(translate('Material', 'Some coefficients are not valid numbers (red cells).'))
        changed_coeffs = old is None or list(self.user[old]['sellmeier']) != coeffs
        if old and old != name:
            del self.user[old]
        self.user[name] = {'sellmeier': coeffs, 'source': self.source.text().strip()}
        OpticalObject.saveUserMaterials(self.user)
        renamed = {old: name} if old and old != name else {}
        updated = [name] if (old and changed_coeffs and self.updateUsers.isChecked()) else []
        changed = OpticalObject.refreshMaterialObjects(renamed=renamed, updated=updated)
        self.dirty = False
        self.current = name
        self.fillList()
        self.selectName(name, silent=True)
        self.load(name)
        if changed:
            self.status.setText(self.status.text() + '\n' + translate('Material', 'Updated: %s. Recompute the rays to see the effect.')
                                % ', '.join(o.Label for o in changed))
        return True

    def revert(self):
        if self.current is not None:
            self.dirty = False
            self.load(self.current)

    def deleteMaterial(self, confirm=True):
        name = self.current
        if self.kind(name) != 'user':
            return
        users = [o for d in FreeCAD.listDocuments().values() for o in d.Objects
                 if OpticalObject.isMaterialObject(o) and o.Material == name]
        if confirm:
            msg = translate('Material', 'Delete the material "%s"?') % name
            if users:
                msg += '\n\n' + translate('Material', 'It is used by: %s. They keep their coefficients and '
                                          'show Material "?" (custom).') % ', '.join(o.Label for o in users)
            if QtWidgets.QMessageBox.question(self, translate('Material', 'Delete material'), msg) != \
                    QtWidgets.QMessageBox.StandardButton.Yes:
                return
        del self.user[name]
        OpticalObject.saveUserMaterials(self.user)
        OpticalObject.refreshMaterialObjects()
        self.dirty = False
        self.current = None
        self.fillList()
        self.list.setCurrentRow(0)

    def applyToTargets(self):
        if not self.targets:
            return
        try:
            coeffs = self.tableCoefficients()
        except ValueError:
            return self.warn(translate('Material', 'Some coefficients are not valid numbers (red cells).'))
        kind = self.kind(self.current)
        saved = kind in ('builtin', 'user') and not self.dirty
        name = self.current if saved else CUSTOM
        doc = self.targets[0].Document
        doc.openTransaction('Apply optical material')
        for obj in self.targets:
            OpticalObject.applyMaterial(obj, name, coeffs)
        doc.commitTransaction()
        if name == CUSTOM:
            self.custom = list(coeffs)
            self.dirty = False
            self.fillList()
            self.selectName(self.customKey(), silent=True)
            self.load(self.customKey())
        self.status.setText(translate('Material', 'Applied %s to %s. Recompute the rays to see the effect.')
                            % (name if name != CUSTOM else translate('Material', 'custom coefficients'),
                               ', '.join(o.Label for o in self.targets)))

    def closeEvent(self, event):
        if self.dirty and self.current is not None and self.kind(self.current) != 'builtin' and not self.confirmDiscard():
            event.ignore()
            return
        event.accept()


def openMaterialManager(targets=None):
    dlg = MaterialManager(targets, Gui.getMainWindow())
    dlg.exec()
    return dlg


class MaterialManagerCommand:
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        targets = [s.Object for s in Gui.Selection.getSelectionEx() if OpticalObject.isMaterialObject(s.Object)]
        openMaterialManager(targets)

    def IsActive(self):
        return True

    def GetResources(self):
        return {'Pixmap': os.path.join(_icondir_, 'materials.svg'),
                'MenuText': QT_TRANSLATE_NOOP('Material', 'Optical materials…'),
                'ToolTip': QT_TRANSLATE_NOOP('Material', 'Create, edit and delete refractive materials (Sellmeier coefficients). '
                                             'With lenses selected, apply a material to them')}


Gui.addCommand('MaterialManager', MaterialManagerCommand())
