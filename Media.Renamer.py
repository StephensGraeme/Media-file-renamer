#!/usr/bin/env python3
"""
Media File Renamer - Renames media files and subtitles based on episode codes (S##E##)
Run with no args to launch the GUI, or pass CLI args as before.
"""

import os
import re
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import threading


# ── Core logic ────────────────────────────────────────────────────────────────

def extract_episode_code(filename):
    pattern = r'[Ss](\d{1,2})[-.]?[Ee](\d{1,2})'
    match = re.search(pattern, filename)
    if match:
        return f"S{match.group(1).zfill(2)}E{match.group(2).zfill(2)}"
    return None


def load_naming_list(list_file):
    code_map = {}
    with open(list_file, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            code = extract_episode_code(line)
            if code:
                code_map[code] = line
    return code_map


def rename_media_files(root_folder, naming_list_file, dry_run=True,
                       extensions=None, subtitle_extensions=None,
                       log_callback=None):
    if extensions is None:
        extensions = ['.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.m4v', '.webm']
    if subtitle_extensions is None:
        subtitle_extensions = ['.srt', '.sub', '.ass', '.ssa', '.vtt', '.idx', '.smi']

    extensions = [e.lower() for e in extensions]
    subtitle_extensions = [e.lower() for e in subtitle_extensions]
    all_extensions = extensions + subtitle_extensions

    def log(msg, tag=''):
        if log_callback:
            log_callback(msg, tag)
        else:
            print(msg)

    log(f"Loading naming list from: {naming_list_file}")
    code_map = load_naming_list(naming_list_file)
    log(f"Found {len(code_map)} episode names in list\n")

    root_path = Path(root_folder)
    renamed_count = 0
    not_found_count = 0

    files_by_code = {}
    for file_path in root_path.rglob('*'):
        if not file_path.is_file():
            continue
        if file_path.suffix.lower() not in all_extensions:
            continue
        code = extract_episode_code(file_path.name)
        if not code:
            continue
        files_by_code.setdefault(code, []).append(file_path)

    for code, file_paths in sorted(files_by_code.items()):
        if code not in code_map:
            for fp in file_paths:
                log(f"⚠  No match: {fp.name} (code: {code})", 'warn')
                not_found_count += 1
            continue

        new_base = code_map[code]
        file_paths.sort(key=lambda p: (p.suffix.lower() not in extensions, p.name))

        for file_path in file_paths:
            suffix = file_path.suffix
            stem = file_path.stem
            is_sub = suffix.lower() in subtitle_extensions

            if is_sub:
                code_match = re.search(r'[Ss]\d{1,2}[Ee]\d{1,2}', stem)
                trail = ''
                if code_match:
                    trail = re.sub(r'^[\.\-_ ]+', '', stem[code_match.end():])
                new_name = f"{new_base}.{trail}{suffix}" if trail else new_base + suffix
            else:
                new_name = new_base + suffix

            new_path = file_path.parent / new_name

            if new_path.exists() and new_path != file_path:
                log(f"⚠  Target exists, skipping: {new_name}", 'warn')
                continue

            file_type = 'subtitle' if is_sub else 'video'

            if dry_run:
                log(f"→  [{file_type}] {file_path.name}\n      → {new_name}", 'dry')
            else:
                try:
                    file_path.rename(new_path)
                    log(f"✓  [{file_type}] {file_path.name}\n      → {new_name}", 'ok')
                    renamed_count += 1
                except Exception as e:
                    log(f"✗  Error renaming {file_path.name}: {e}", 'error')

    log("─" * 60)
    if dry_run:
        log("DRY RUN COMPLETE — no files modified  (pass --execute to rename)")
    else:
        log(f"COMPLETE — {renamed_count} file(s) renamed")
    if not_found_count:
        log(f"Warning: {not_found_count} file(s) had no matching name in the list", 'warn')
    log("─" * 60)


# ── GUI ───────────────────────────────────────────────────────────────────────

COLORS = {
    'bg':      '#1e1e1e',
    'surface': '#2a2a2a',
    'border':  '#3a3a3a',
    'accent':  '#378ADD',
    'text':    '#e8e8e8',
    'muted':   '#888',
    'ok':      '#7ec88a',
    'warn':    '#e8a838',
    'error':   '#e06c75',
    'dry':     '#61afef',
}

class RenamerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title('Media File Renamer')
        self.root.configure(bg=COLORS['bg'])
        self.root.geometry('860x640')
        self.root.minsize(700, 500)

        self.folder_var = tk.StringVar()
        self.list_var   = tk.StringVar()
        self.dry_var    = tk.BooleanVar(value=True)

        self.vid_exts  = ['.mp4', '.mkv', '.avi', '.mov', '.wmv', '.m4v', '.webm']
        self.sub_exts  = ['.srt', '.sub', '.ass', '.ssa', '.vtt', '.idx', '.smi']
        self.vid_vars  = {e: tk.BooleanVar(value=True) for e in self.vid_exts}
        self.sub_vars  = {e: tk.BooleanVar(value=True) for e in self.sub_exts}

        self._build_ui()

    def _build_ui(self):
        pad = {'padx': 16, 'pady': 8}

        # ── Header
        hdr = tk.Frame(self.root, bg=COLORS['surface'],
                       highlightthickness=1,
                       highlightbackground=COLORS['border'])
        hdr.pack(fill='x')
        tk.Label(hdr, text='Media File Renamer', bg=COLORS['surface'],
                 fg=COLORS['text'], font=('Helvetica', 15, 'bold'),
                 pady=12, padx=16).pack(side='left')
        tk.Label(hdr, text='rename video & subtitle files by episode code',
                 bg=COLORS['surface'], fg=COLORS['muted'],
                 font=('Helvetica', 11)).pack(side='left', padx=4)

        # ── Paths
        paths = tk.Frame(self.root, bg=COLORS['bg'])
        paths.pack(fill='x', **pad)

        self._path_row(paths, 'Media folder', self.folder_var,
                       lambda: self._pick_folder(), 0)
        self._path_row(paths, 'Naming list (.txt)', self.list_var,
                       lambda: self._pick_file(), 1)
        paths.columnconfigure(1, weight=1)

        # ── Extensions
        ext_frame = tk.LabelFrame(self.root, text='File extensions',
                                  bg=COLORS['bg'], fg=COLORS['muted'],
                                  font=('Helvetica', 10),
                                  bd=1, relief='groove',
                                  highlightbackground=COLORS['border'])
        ext_frame.pack(fill='x', padx=16, pady=(0, 8))

        self._ext_row(ext_frame, 'Video', self.vid_vars, 0)
        self._ext_row(ext_frame, 'Subtitles', self.sub_vars, 1)

        # ── Controls
        ctrl = tk.Frame(self.root, bg=COLORS['bg'])
        ctrl.pack(fill='x', padx=16, pady=(0, 8))

        dry_cb = tk.Checkbutton(ctrl, text='Dry run (preview only)',
                                variable=self.dry_var,
                                bg=COLORS['bg'], fg=COLORS['text'],
                                selectcolor=COLORS['surface'],
                                activebackground=COLORS['bg'],
                                activeforeground=COLORS['text'],
                                font=('Helvetica', 11))
        dry_cb.pack(side='left')

        self.run_btn = tk.Button(ctrl, text='▶  Run',
                                 command=self._run,
                                 bg=COLORS['accent'], fg='white',
                                 activebackground='#185FA5',
                                 activeforeground='white',
                                 font=('Helvetica', 11, 'bold'),
                                 relief='flat', padx=20, pady=6,
                                 cursor='hand2')
        self.run_btn.pack(side='right')

        tk.Button(ctrl, text='Clear log',
                  command=self._clear_log,
                  bg=COLORS['surface'], fg=COLORS['muted'],
                  activebackground=COLORS['border'],
                  font=('Helvetica', 10),
                  relief='flat', padx=12, pady=6,
                  cursor='hand2').pack(side='right', padx=8)

        tk.Button(ctrl, text='✨ Generate AI Prompt',
                  command=self._generate_ai_prompt,
                  bg=COLORS['surface'], fg=COLORS['text'],
                  activebackground=COLORS['border'],
                  font=('Helvetica', 10),
                  relief='flat', padx=12, pady=6,
                  cursor='hand2').pack(side='right', padx=0)

        # ── Log
        log_frame = tk.Frame(self.root, bg=COLORS['bg'])
        log_frame.pack(fill='both', expand=True, padx=16, pady=(0, 16))

        tk.Label(log_frame, text='Output', bg=COLORS['bg'],
                 fg=COLORS['muted'], font=('Helvetica', 10)).pack(anchor='w')

        self.log_text = tk.Text(log_frame,
                                bg=COLORS['surface'], fg=COLORS['text'],
                                insertbackground=COLORS['text'],
                                font=('Courier', 11),
                                relief='flat', padx=10, pady=8,
                                wrap='word',
                                highlightthickness=1,
                                highlightbackground=COLORS['border'])
        self.log_text.pack(fill='both', expand=True)

        scrollbar = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.place(relx=1, rely=0, relheight=1, anchor='ne')

        for tag, fg in [('ok', COLORS['ok']), ('warn', COLORS['warn']),
                        ('error', COLORS['error']), ('dry', COLORS['dry']),
                        ('muted', COLORS['muted'])]:
            self.log_text.tag_config(tag, foreground=fg)

        self.log_text.configure(state='disabled')

    def _path_row(self, parent, label, var, cmd, row):
        tk.Label(parent, text=label, bg=COLORS['bg'], fg=COLORS['muted'],
                 font=('Helvetica', 10), width=18, anchor='w').grid(
                     row=row, column=0, sticky='w', pady=3)
        entry = tk.Entry(parent, textvariable=var,
                         bg=COLORS['surface'], fg=COLORS['text'],
                         insertbackground=COLORS['text'],
                         relief='flat', font=('Courier', 11),
                         highlightthickness=1,
                         highlightbackground=COLORS['border'])
        entry.grid(row=row, column=1, sticky='ew', padx=8)
        tk.Button(parent, text='Browse', command=cmd,
                  bg=COLORS['surface'], fg=COLORS['text'],
                  activebackground=COLORS['border'],
                  relief='flat', padx=10, pady=3,
                  font=('Helvetica', 10), cursor='hand2').grid(
                      row=row, column=2, sticky='e')

    def _ext_row(self, parent, label, var_dict, row):
        tk.Label(parent, text=label, bg=COLORS['bg'], fg=COLORS['muted'],
                 font=('Helvetica', 10), width=10, anchor='w').grid(
                     row=row, column=0, padx=(10, 4), pady=4, sticky='w')
        f = tk.Frame(parent, bg=COLORS['bg'])
        f.grid(row=row, column=1, sticky='w', pady=4)
        for ext, var in var_dict.items():
            cb = tk.Checkbutton(f, text=ext, variable=var,
                                bg=COLORS['bg'], fg=COLORS['text'],
                                selectcolor=COLORS['surface'],
                                activebackground=COLORS['bg'],
                                font=('Courier', 10))
            cb.pack(side='left', padx=2)

    def _pick_folder(self):
        d = filedialog.askdirectory()
        if d:
            self.folder_var.set(d)

    def _pick_file(self):
        folder = self.folder_var.get().strip()
        initial = folder if folder and os.path.isdir(folder) else None
        f = filedialog.askopenfilename(initialdir=initial,
                                       filetypes=[('Text files', '*.txt'),
                                                  ('All files', '*.*')])
        if f:
            self.list_var.set(f)

    def _log(self, msg, tag=''):
        self.log_text.configure(state='normal')
        if tag:
            self.log_text.insert('end', msg + '\n', tag)
        else:
            self.log_text.insert('end', msg + '\n')
        self.log_text.see('end')
        self.log_text.configure(state='disabled')

    def _clear_log(self):
        self.log_text.configure(state='normal')
        self.log_text.delete('1.0', 'end')
        self.log_text.configure(state='disabled')

    def _generate_ai_prompt(self):
        """Show a dialog asking for the series name, then copy the prompt to clipboard."""
        dialog = tk.Toplevel(self.root)
        dialog.title('Generate AI Prompt')
        dialog.configure(bg=COLORS['bg'])
        dialog.resizable(False, False)
        dialog.grab_set()  # Modal

        # Center the dialog over the main window
        dialog.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() // 2) - 220
        y = self.root.winfo_y() + (self.root.winfo_height() // 2) - 70
        dialog.geometry(f'440x140+{x}+{y}')

        tk.Label(dialog, text='Series name', bg=COLORS['bg'], fg=COLORS['muted'],
                 font=('Helvetica', 10)).pack(anchor='w', padx=16, pady=(16, 4))

        series_var = tk.StringVar()
        entry = tk.Entry(dialog, textvariable=series_var,
                         bg=COLORS['surface'], fg=COLORS['text'],
                         insertbackground=COLORS['text'],
                         relief='flat', font=('Helvetica', 12),
                         highlightthickness=1,
                         highlightbackground=COLORS['border'])
        entry.pack(fill='x', padx=16)
        entry.focus_set()

        btn_frame = tk.Frame(dialog, bg=COLORS['bg'])
        btn_frame.pack(fill='x', padx=16, pady=12)

        def do_copy(event=None):
            name = series_var.get().strip()
            if not name:
                messagebox.showerror('Error', 'Please enter a series name.', parent=dialog)
                return
            dotted_name = re.sub(r'[^A-Za-z0-9]+', '.', name).strip('.')
            prompt = (
                f"Could you give me an entire list of the episodes of '{name}' as a text file, "
                f"but could you denote each episode with '{dotted_name}-S##E##-' (S then the season number then E "
                "and the episode number, both padded),then the episode name but replace any spaces "
                "with '.' and take out any non alpha-numeric characters, please ensure that there "
                "is exactly one episode per line and that all seasons and episodes are included."
            )
            self.root.clipboard_clear()
            self.root.clipboard_append(prompt)
            self.root.update()  # Keep clipboard after dialog closes
            dialog.destroy()
            self._log(f"✓  AI prompt for '{name}' copied to clipboard.", 'ok')

        entry.bind('<Return>', do_copy)

        tk.Button(btn_frame, text='Copy to Clipboard',
                  command=do_copy,
                  bg=COLORS['accent'], fg='white',
                  activebackground='#185FA5',
                  activeforeground='white',
                  font=('Helvetica', 10, 'bold'),
                  relief='flat', padx=14, pady=5,
                  cursor='hand2').pack(side='right')

        tk.Button(btn_frame, text='Cancel',
                  command=dialog.destroy,
                  bg=COLORS['surface'], fg=COLORS['muted'],
                  activebackground=COLORS['border'],
                  font=('Helvetica', 10),
                  relief='flat', padx=14, pady=5,
                  cursor='hand2').pack(side='right', padx=8)

    def _run(self):
        folder = self.folder_var.get().strip()
        lst    = self.list_var.get().strip()
        if not folder:
            messagebox.showerror('Error', 'Please select a media folder.')
            return
        if not lst:
            messagebox.showerror('Error', 'Please select a naming list file.')
            return
        if not os.path.isdir(folder):
            messagebox.showerror('Error', f'Folder not found:\n{folder}')
            return
        if not os.path.isfile(lst):
            messagebox.showerror('Error', f'File not found:\n{lst}')
            return

        exts     = [e for e, v in self.vid_vars.items() if v.get()]
        sub_exts = [e for e, v in self.sub_vars.items() if v.get()]

        if not self.dry_var.get():
            if not messagebox.askyesno('Confirm',
                    'Dry run is OFF — files will actually be renamed.\n\nContinue?'):
                return

        self.run_btn.configure(state='disabled', text='Running…')

        def task():
            rename_media_files(folder, lst,
                               dry_run=self.dry_var.get(),
                               extensions=exts,
                               subtitle_extensions=sub_exts,
                               log_callback=lambda m, t='': self.root.after(
                                   0, self._log, m, t))
            self.root.after(0, lambda: self.run_btn.configure(
                state='normal', text='▶  Run'))

        threading.Thread(target=task, daemon=True).start()


# ── Entry point ───────────────────────────────────────────────────────────────

def main_cli():
    media_folder = sys.argv[1]
    naming_list  = sys.argv[2]
    execute      = '--execute' in sys.argv

    if not os.path.exists(media_folder):
        print(f"Error: Media folder not found: {media_folder}")
        sys.exit(1)
    if not os.path.exists(naming_list):
        print(f"Error: Naming list file not found: {naming_list}")
        sys.exit(1)

    rename_media_files(media_folder, naming_list, dry_run=not execute)


if __name__ == '__main__':
    if len(sys.argv) >= 3:
        # CLI mode
        main_cli()
    else:
        # GUI mode
        root = tk.Tk()
        app = RenamerGUI(root)
        root.mainloop()