"""DL3000 v1.05 offline calibration viewer. LAN queries are read-only."""
import binascii
import math
import socket
import struct
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, simpledialog

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from openpyxl import Workbook

from dl3000_read import GROUPS, calibration, select
from read_cal_lan import parse, ID, PAIR

LAYOUT = {name: (base, n) for name, base, n in GROUPS}
FIELDS = ('a', 'b', 't')
UNITS = {'I_set': 'A', 'I0': 'A', 'I1': 'A', 'V0': 'V', 'V1': 'V',
         'V_set_15': 'V', 'V_set_150': 'V'}


def crc(raw):
    return struct.pack('<H', binascii.crc_hqx(raw, 0xebcc))


def identity(raw):
    if len(raw) != 32 or crc(raw[:30]) != raw[30:]:
        raise ValueError('MODEL.CONF length or CRC mismatch')
    fields = tuple(x.rstrip(b'\0').decode('ascii') for x in (raw[:10], raw[10:30]))
    if not all(x.isalnum() for x in fields):
        raise ValueError('Invalid model or serial')
    return fields


def check_lan(host, model, raw, port=5555):
    offsets = calibration(raw)['tail_u16']
    with socket.create_connection((host, port), timeout=4) as sock, sock.makefile('rb') as stream:
        def ask(query):
            sock.sendall((query + '\r\n').encode('ascii'))
            line = stream.readline(1024)
            if not line.endswith(b'\n'):
                raise ValueError('Incomplete SCPI reply')
            return parse(query, line.decode('ascii').strip())
        reply = ask(ID)
        if tuple(x.strip() for x in reply.split(',')[1:3]) != model:
            raise ValueError('Model or serial mismatch. Check MODEL.CONF and host.')
        if tuple(ask(PAIR)) != offsets:
            raise ValueError('Identity matches but CC offsets differ.')
    return reply


def edit(raw, name, index, values):
    calibration(raw)
    base, n = LAYOUT[name]
    if not 0 <= index < n or len(values) != 3:
        raise ValueError('Invalid slot or field count')
    buf = bytearray(raw)
    for j, value in enumerate(values):
        struct.pack_into('<f', buf, base + 4*(index+j*n), value)
    buf[-2:] = crc(buf[:-2])
    g = calibration(buf)['groups'][name]
    if g['a'][index] <= 0:
        raise ValueError('Gain must be positive')
    last = -math.inf
    padding = False
    for t in g['t']:
        if t == 0:
            padding = True
        elif padding or t <= last:
            raise ValueError('Use increasing thresholds followed by zeros')
        last = t
    return bytes(buf)


def save_new(path, raw):
    calibration(raw)
    with path.open('xb') as out:
        out.write(raw)
    if path.read_bytes() != raw:
        raise IOError('Readback mismatch')


def rows(raw, name):
    g = calibration(raw)['groups'][name]
    return list(zip(*(g[k] for k in FIELDS)))


def curve(raw, name, ppm=False):
    """Plot each interval separately. Do not extend into zero-padded slots."""
    g = calibration(raw)['groups'][name]
    ts = [t for t in g['t'] if t > 0]
    if len(ts) < 2:
        return []
    result = []
    for lo, hi in zip(ts, ts[1:]):
        i = select(lo, g['t'])
        a, b = g['a'][i], g['b'][i]
        xs = [lo+(hi-lo)*j/50 for j in range(51)]
        ys = []
        for x in xs:
            y = (x-b)/a if '_set' in name else a*x+b
            ys.append((y-x)*(1e6/x if ppm else 1000 if name in UNITS else 1))
        result.append((xs, ys))
    return result


def differences(raw, other):
    return [(i, a, b) for i, (a,b) in enumerate(zip(raw, other)) if a != b]


def export(path, raw, other=None):
    book = Workbook()
    summary = book.active
    summary.title = 'Records'
    summary.append(['Record', 'Date field', 'Offset CFE', 'Offset D00', 'CRC16'])
    for label, data in [('Working', raw), ('Comparison', other)]:
        if data is not None:
            cal = calibration(data)
            summary.append([label, cal['date_field'], *cal['tail_u16'], data[-2:][::-1].hex()])
            summary.cell(summary.max_row, 2).data_type = 's'
    for name in LAYOUT:
        sheet = book.create_sheet(name)
        sheet.append(['Slot', 'Gain', 'Intercept', 'Threshold', 'Compare gain',
                      'Compare intercept', 'Compare threshold', 'Changed'])
        compare = rows(other, name) if other else None
        for i, row in enumerate(rows(raw, name)):
            sheet.append([i, *row] + ([*compare[i], row != compare[i]] if compare else []))
    if other:
        sheet = book.create_sheet('Byte differences')
        sheet.append(['Offset', 'Working', 'Comparison'])
        for i, a, b in differences(raw, other):
            sheet.append([hex(i), a, b])
    for sheet in book:
        sheet.freeze_panes = 'B2'
        sheet.auto_filter.ref = sheet.dimensions
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width = 23
    with path.open('xb') as out:
        book.save(out)


class Viewer:
    def __init__(self, root):
        self.root = root
        root.title('DL3000  |  Calibration workbench')
        root.geometry('1180x780')
        self.raw = self.original = self.other = self.model = None
        self.source = self.comparison = ''
        self.name = tk.StringVar(value='I_set')
        self.ppm = tk.BooleanVar()
        self.status = tk.StringVar(value='Open CalData.txt or CalDataBack.txt to begin.')
        self.info = tk.StringVar()
        self.diff = tk.StringVar()
        bar = ttk.Frame(root, padding=8)
        bar.pack(fill='x')
        for title, action in [('Open record', self.open), ('Compare', self.compare),
                              ('MODEL.CONF', self.config), ('Check LAN', self.lan),
                              ('Excel', self.excel), ('Save new binary', self.save),
                              ('Reset edits', self.reset)]:
            ttk.Button(bar, text=title, command=lambda fn=action:self.run(fn)).pack(side='left', padx=2)
        ttk.Label(root, textvariable=self.info, padding=6, wraplength=1050).pack(anchor='w')
        options = ttk.Frame(root, padding=6)
        options.pack(fill='x')
        combo = ttk.Combobox(options, textvariable=self.name, values=list(LAYOUT), state='readonly')
        combo.pack(side='left')
        combo.bind('<<ComboboxSelected>>', lambda e:self.run(self.refresh))
        ttk.Checkbutton(options, text='Relative correction (ppm)', variable=self.ppm,
                        command=lambda:self.run(self.refresh)).pack(side='left', padx=8)
        ttk.Button(options, text='Edit selected slot', command=lambda:self.run(self.change)).pack(side='left')
        ttk.Label(options, textvariable=self.diff).pack(side='left', padx=8)
        ttk.Label(root, textvariable=self.status, padding=8, wraplength=1050).pack(side='bottom', fill='x')
        pane = ttk.Panedwindow(root, orient='vertical')
        pane.pack(fill='both', expand=True)
        chart, grid = ttk.Frame(pane), ttk.Frame(pane)
        pane.add(chart, weight=3)
        pane.add(grid, weight=2)
        fig = Figure(figsize=(9,3), tight_layout=True)
        self.ax = fig.subplots()
        self.canvas = FigureCanvasTkAgg(fig, master=chart)
        NavigationToolbar2Tk(self.canvas, chart)
        self.canvas.get_tk_widget().pack(fill='both', expand=True)
        cols = ('Slot','Gain','Intercept','Threshold','Other gain','Other intercept','Other threshold')
        self.table = ttk.Treeview(grid, columns=cols, show='headings', height=10, selectmode='browse')
        for c in cols:
            self.table.heading(c, text=c)
            self.table.column(c, width=65 if c=='Slot' else 144, anchor='e')
        self.table.tag_configure('changed', background='#ffedb5')
        scroll = ttk.Scrollbar(grid, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)

    def run(self, fn):
        try:
            if self.raw is None and fn != self.open:
                raise ValueError('Open a calibration record first.')
            fn()
        except Exception as exc:
            self.status.set(str(exc))
            messagebox.showerror('Calibration', str(exc))

    def discard(self):
        return self.raw == self.original or messagebox.askyesno('Working copy', 'Discard current edits?')

    def open(self):
        file = filedialog.askopenfilename(title='Open calibration record')
        if not file or not self.discard():
            return
        path = Path(file)
        data = path.read_bytes()
        calibration(data)
        self.original = self.raw = data
        self.source = str(path)
        self.other = self.model = None
        self.status.set('Record CRC valid. No instrument connection.')
        for name in ('MODEL.CONF', 'CalDataBack.txt' if path.name.lower()=='caldata.txt' else 'CalData.txt'):
            item = path.with_name(name)
            if item.is_file() and not item.samefile(path):
                try:
                    if name=='MODEL.CONF':
                        self.model = identity(item.read_bytes())
                    else:
                        self.load_other(item)
                except Exception as exc:
                    messagebox.showwarning(name, str(exc))
        self.refresh()

    def load_other(self, path):
        data = path.read_bytes()
        calibration(data)
        self.other, self.comparison = data, str(path)

    def compare(self):
        file = filedialog.askopenfilename(title='Compare against another record')
        if file:
            self.load_other(Path(file))
            self.refresh()

    def config(self):
        file = filedialog.askopenfilename(title='Select MODEL.CONF')
        if file:
            self.model = identity(Path(file).read_bytes())
            self.status.set('MODEL.CONF CRC valid. LAN identity not checked.')
            self.refresh()

    def lan(self):
        if not self.model:
            raise ValueError('Load a matching MODEL.CONF first')
        host = simpledialog.askstring('LAN', 'Load IP or hostname (TCP 5555)')
        if host and host.strip():
            self.status.set('Checking model, serial and offsets...')
            self.root.update_idletasks()
            reply = check_lan(host.strip(), self.model, self.raw)
            self.status.set('Model, serial and offsets match. Tables not checked over LAN. ' + reply)

    def reset(self):
        if self.discard():
            self.raw = self.original
            self.refresh()

    def change(self):
        selection = self.table.selection()
        if not selection:
            raise ValueError('Select a row first')
        i, name = int(selection[0]), self.name.get()
        value = simpledialog.askstring('Working copy only', f'{name} [{i}]   Gain, intercept, threshold',
                                       initialvalue=', '.join(map(str,rows(self.raw, name)[i])))
        if value:
            self.raw = edit(self.raw, name, i, list(map(float,value.split(','))))
            self.refresh()
            self.table.selection_set(str(i))
            self.table.see(str(i))
            self.status.set('Working copy changed. CRC recomputed. Physical accuracy is unverified.')

    def excel(self):
        file = filedialog.asksaveasfilename(defaultextension='.xlsx', initialfile='coefficients.xlsx')
        if file:
            export(Path(file), self.raw, self.other)
            self.status.set('Workbook saved to ' + file)

    def save(self):
        file = filedialog.asksaveasfilename(defaultextension='.bin', initialfile='candidate.bin')
        if file:
            path = Path(file)
            if path.suffix.lower() != '.bin':
                raise ValueError('Choose a new .bin filename')
            if messagebox.askyesno('Offline candidate', 'Save a local binary? CRC does not verify accuracy. Do not install on the load.'):
                save_new(path, self.raw)
                self.status.set('Local binary verified byte for byte. ' + file)

    def refresh(self):
        name = self.name.get()
        cal = calibration(self.raw)
        label = ' / '.join(self.model) if self.model else 'No MODEL.CONF'
        edited = 'EDITED' if self.raw != self.original else 'Original'
        self.info.set(f"{edited}   {self.source}\n{label}   |   Date {cal['date_field']}   |   CRC {self.raw[-2:][::-1].hex().upper()}   |   Offsets {cal['tail_u16']}" +
                      ('\nCompare  ' + self.comparison if self.other else ''))
        self.table.delete(*self.table.get_children())
        other = rows(self.other, name) if self.other else None
        changes = 0
        for i, row in enumerate(rows(self.raw, name)):
            changed = bool(other and row != other[i])
            changes += changed
            values = row + (other[i] if other else ())
            self.table.insert('', 'end', iid=str(i), values=[i]+[f'{v:.9g}' for v in values],
                              tags=('changed',) if changed else ())
        self.diff.set(f'{changes} changed rows here, {len(differences(self.raw,self.other))} bytes overall' if other else '')
        ax = self.ax
        ax.clear()
        unit = UNITS.get(name, 'raw units')
        ax.set_xlabel(('Setpoint' if '_set' in name else 'Prescaled input') + f' ({unit})')
        ax.set_ylabel('Correction (' + ('ppm' if self.ppm.get() else 'm'+unit if name in UNITS else unit) + ')')
        ax.grid(alpha=.2)
        for data, title, color, style in [(self.raw, 'Working', '#006787','-'), (self.other,'Comparison','#d66618','--')]:
            if data:
                for i,(xs,ys) in enumerate(curve(data,name,self.ppm.get())):
                    ax.plot(xs,ys,style,color=color,label=title if not i else None)
        if ax.lines:
            ax.legend()
        else:
            ax.text(.5,.5,'No positive threshold interval',transform=ax.transAxes,ha='center')
        self.canvas.draw()


if __name__ == '__main__':
    root = tk.Tk()
    Viewer(root)
    root.mainloop()
