"""Studio Paket — jalankan dengan python app.py."""
import queue
import threading
import tkinter as tk
from pathlib import PurePosixPath
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

from studio import MAX_TEXT, Package, apply_plan, ask_model, kind, open_image, output_file


class Studio:
    def __init__(self, root):
        self.root = root
        root.title('Studio Paket · Penjelajah aset lokal')
        root.geometry('1060x680')
        self.package = None
        self.names = []
        self.text = self.image = self.photo = None
        self.busy = False
        self.status = tk.StringVar(value='Buka paket ZIP, APK, IPA, JAR, atau arsip game berbasis ZIP.')
        self.query = tk.StringVar()
        self.category = tk.StringVar(value='Semua')
        self.model = tk.StringVar(value='qwen2.5-coder:3b')

        top = ttk.Frame(root, padding=10)
        top.pack(fill='x')
        ttk.Button(top, text='Buka paket…', command=self.open).pack(side='left')
        ttk.Button(top, text='Buat kode dengan AI…', command=lambda: self.ai('code')).pack(side='right')
        ttk.Entry(top, textvariable=self.model, width=20).pack(side='right', padx=6)
        ttk.Label(top, text='Model Ollama:').pack(side='right')
        pane = ttk.Panedwindow(root, orient='horizontal')
        pane.pack(fill='both', expand=True, padx=10)
        left, right = ttk.Frame(pane), ttk.Frame(pane)
        pane.add(left, weight=2)
        pane.add(right, weight=3)
        filters = ttk.Frame(left)
        filters.pack(fill='x', pady=5)
        ttk.Label(filters, text='Cari').pack(side='left')
        ttk.Entry(filters, textvariable=self.query).pack(side='left', expand=True, fill='x', padx=4)
        ttk.Combobox(filters, textvariable=self.category, state='readonly', width=10,
                     values=('Semua', 'Gambar', 'Audio', 'Font', 'Teks/kode', 'Lainnya')).pack(side='left')
        wrap = ttk.Frame(left)
        wrap.pack(fill='both', expand=True)
        self.listing = tk.Listbox(wrap, selectmode='extended', exportselection=False, width=40)
        scroll = ttk.Scrollbar(wrap, command=self.listing.yview)
        scroll.pack(side='right', fill='y')
        self.listing.configure(yscrollcommand=scroll.set)
        self.listing.pack(fill='both', expand=True)
        self.listing.bind('<<ListboxSelect>>', self.preview)
        ttk.Button(left, text='Ekspor pilihan…', command=self.export).pack(anchor='w', pady=6)
        self.title = ttk.Label(right, text='Pratinjau', padding=6, wraplength=480)
        self.title.pack(fill='x')
        self.preview_area = ttk.Frame(right)
        self.preview_area.pack(fill='both', expand=True)
        buttons = ttk.Frame(right)
        buttons.pack(fill='x', pady=6)
        self.edit_btn = ttk.Button(buttons, text='Sunting teks…', command=self.edit)
        self.ai_btn = ttk.Button(buttons, text='Ubah aset dengan AI…', command=lambda: self.ai('asset'))
        self.edit_btn.pack(side='left')
        self.ai_btn.pack(side='left', padx=4)
        ttk.Label(root, textvariable=self.status, padding=8, wraplength=980).pack(fill='x')
        self.query.trace_add('write', self.refresh)
        self.category.trace_add('write', self.refresh)
        self.refresh()
        root.protocol('WM_DELETE_WINDOW', self.close)

    def close(self):
        if self.package:
            self.package.close()
        self.root.destroy()

    def open(self):
        path = filedialog.askopenfilename(title='Pilih paket', filetypes=[('Paket ZIP', '*.zip *.apk *.jar *.ipa *.love'), ('Semua berkas', '*')])
        if not path:
            return
        try:
            package = Package(path)
        except Exception as exc:
            messagebox.showerror('Gagal membuka paket', str(exc))
            return
        if self.package:
            self.package.close()
        self.package = package
        self.root.title('Studio Paket · ' + package.path.name)
        self.query.set('')
        self.category.set('Semua')

    def refresh(self, *_):
        self.listing.delete(0, 'end')
        self.names = []
        if self.package:
            term, cat = self.query.get().casefold(), self.category.get()
            self.names = sorted(n for n in self.package.entries if term in n.casefold() and (cat == 'Semua' or kind(n) == cat))
            if self.names:
                self.listing.insert('end', *self.names)
            self.status.set(f'{len(self.names)} berkas cocok · {self.package.skipped} entri tidak aman/duplikat dilewati. Ctrl/Shift untuk memilih beberapa.')
        self.preview()

    def selected(self):
        return [self.names[i] for i in self.listing.curselection()]

    def preview(self, *_):
        for child in self.preview_area.winfo_children():
            child.destroy()
        self.text = self.image = self.photo = None
        self.edit_btn.configure(state='disabled')
        self.ai_btn.configure(state='disabled')
        names = self.selected()
        if len(names) != 1:
            self.title.configure(text=f'{len(names)} berkas dipilih' if names else 'Pilih satu berkas untuk pratinjau.')
            return
        name = names[0]
        size = self.package.entries[name].file_size
        self.title.configure(text=f'{name}  ·  {kind(name)}  ·  {size:,} byte')
        try:
            if kind(name) == 'Gambar':
                from PIL import ImageTk
                self.image = open_image(self.package.read(name))
                self.photo = thumbnail(self.image, ImageTk)
                ttk.Label(self.preview_area, image=self.photo).pack(expand=True)
            elif kind(name) == 'Teks/kode':
                text = self.package.read(name, MAX_TEXT).decode('utf-8')
                if '\x00' in text:
                    raise ValueError('Data biner; pratinjau teks tidak tersedia.')
                box = ScrolledText(self.preview_area, wrap='word')
                box.insert('1.0', text)
                box.configure(state='disabled')
                box.pack(fill='both', expand=True)
                self.text = text
                self.edit_btn.configure(state='normal')
            else:
                data = self.package.read(name, 256, prefix=True)
                lines = [f'{offset:04x}   ' + data[offset:offset + 16].hex(' ') for offset in range(0, len(data), 16)]
                ttk.Label(self.preview_area, text='Pratinjau biner · hingga 256 byte pertama', padding=6).pack(anchor='w')
                box = ScrolledText(self.preview_area, wrap='none')
                box.insert('1.0', '\n'.join(lines))
                box.configure(state='disabled')
                box.pack(fill='both', expand=True)
                return
            self.ai_btn.configure(state='normal')
        except Exception as exc:
            self.image = self.text = None
            ttk.Label(self.preview_area, text=f'Tidak dapat menampilkan aset:\n{exc}', wraplength=420).pack(pady=15)

    def export(self):
        names = self.selected()
        if not names:
            messagebox.showinfo('Ekspor', 'Pilih berkas terlebih dahulu.')
            return
        single = len(names) == 1
        dest = filedialog.asksaveasfilename(title='Ekspor pilihan', initialfile=PurePosixPath(names[0]).name if single else 'aset-pilihan.zip')
        if not dest:
            return
        try:
            if single:
                with output_file(dest, self.package.path) as out:
                    out.write(self.package.read(names[0]))
            else:
                self.package.export(names, dest)
            self.status.set(f'{len(names)} berkas diekspor ke {dest}')
        except Exception as exc:
            messagebox.showerror('Ekspor gagal', str(exc))

    def edit(self):
        if self.text is not None:
            self.draft(self.selected()[0], self.text, None, self.package.path)

    def ai(self, mode):
        if self.busy:
            messagebox.showinfo('AI lokal', 'Tunggu permintaan AI yang sedang berjalan.')
            return
        name, content, image = 'kode-baru.txt', '', None
        if mode == 'asset':
            if self.image is None and self.text is None:
                return
            name = self.selected()[0]
            content, image = self.text or '', self.image
            mode = 'image' if image is not None else 'edit'
        hint = ('Operasi: cermin, balik vertikal, putar 90/180/270°, atau monokrom.' if mode == 'image' else
                'Teks terpilih dan instruksi dikirim ke Ollama lokal.' if mode == 'edit' else 'Sebutkan bahasa dan fungsi kode yang ingin dibuat.')
        prompt = simpledialog.askstring('Instruksi AI', hint + '\n\nInstruksi:', parent=self.root)
        if not prompt:
            return
        model = self.model.get()
        source = self.package.path if self.package else None
        result = queue.Queue()
        self.busy = True
        self.status.set('Menunggu Ollama lokal…')

        def worker():
            try:
                answer = ask_model(model, prompt, mode, content)
                result.put((None, None, apply_plan(image, answer)) if mode == 'image' else (None, answer, None))
            except Exception as exc:
                result.put((str(exc), None, None))

        def poll():
            try:
                error, text, picture = result.get_nowait()
            except queue.Empty:
                self.root.after(150, poll)
                return
            self.busy = False
            if error is not None:
                self.status.set('Permintaan AI gagal. Paket tidak diubah.')
                messagebox.showerror('AI lokal gagal', error + '\nPastikan Ollama berjalan dan model tersedia.')
            else:
                self.status.set('Draf siap ditinjau; belum disimpan.')
                self.draft(name, text, picture, source)

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(150, poll)

    def draft(self, name, text, picture, source):
        win = tk.Toplevel(self.root)
        win.title('Tinjau draf · ' + name)
        ttk.Label(win, text='Periksa hasil sebelum menyimpan. Kode tidak dijalankan.', padding=8).pack()
        if picture is None:
            editor = ScrolledText(win, width=80, height=25, undo=True)
            editor.insert('1.0', text)
            editor.pack(fill='both', expand=True)
        else:
            from PIL import ImageTk
            win.photo = thumbnail(picture, ImageTk)
            ttk.Label(win, image=win.photo).pack()
            name = str(PurePosixPath(name).with_suffix('.png'))

        def save():
            dest = filedialog.asksaveasfilename(parent=win, initialfile=PurePosixPath(name).name)
            if not dest:
                return
            try:
                with output_file(dest, source, self.package.path if self.package else None) as out:
                    if picture is not None:
                        picture.save(out, format='PNG')
                    else:
                        out.write(editor.get('1.0', 'end-1c').encode('utf-8'))
                self.status.set('Salinan disimpan: ' + dest)
                win.destroy()
            except Exception as exc:
                messagebox.showerror('Gagal menyimpan', str(exc), parent=win)

        ttk.Button(win, text='Simpan sebagai…', command=save).pack(pady=8)


def thumbnail(image, image_tk):
    small = image.copy()
    small.thumbnail((520, 420))
    return image_tk.PhotoImage(small)


if __name__ == '__main__':
    root = tk.Tk()
    Studio(root)
    root.mainloop()
