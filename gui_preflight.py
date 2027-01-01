"""Local Windows-friendly Tk interface; no upload or alteration of DXF files."""
from pathlib import Path
import queue,sys,threading,uuid,webbrowser
from datetime import datetime
from batch_preflight import run_files,collect_directory
from review_profiles import load_profile,resolve_profile

def analyze_selection(files,output,gap,min_clearance,progress=None):
    return run_files(files,output,gap,min_clearance,progress=progress)

def main(argv=None):
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    inputs=list(sys.argv[1:] if argv is None else argv)
    smoke=inputs==['--smoke-test']
    if smoke:inputs=[]
    root=tk.Tk()
    if smoke:root.withdraw()
    root.title('CAD Preflight 0.3 — DXF review')
    root.geometry('840x620');root.minsize(630,550)
    style=ttk.Style(root);style.configure('Header.TLabel',font=('Segoe UI',19,'bold'))
    style.configure('Note.TLabel',font=('Segoe UI',10))
    frame=ttk.Frame(root,padding=20);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='CAD Preflight 0.3',style='Header.TLabel').pack(anchor='w')
    ttk.Label(frame,text='DXF review / Проверка чертежей · READ ONLY',style='Note.TLabel').pack(anchor='w',pady=(0,12))
    files=[];events=queue.Queue();running=False;result_dir=None
    status=tk.StringVar(value='Выберите DXF / Choose DXF files');gap=tk.StringVar(value='0.1');clearance=tk.StringVar(value='')
    profile=tk.StringVar(value='Custom / Свои параметры')
    selectrow=ttk.Frame(frame);selectrow.pack(fill='x')
    listing=tk.Listbox(frame,height=9,selectmode='extended');listing.pack(fill='both',expand=True,pady=8)
    def replace_paths(selected):
        nonlocal files
        files=[Path(p) for p in selected];listing.delete(0,'end')
        for f in files:listing.insert('end',str(f))
        status.set(f'{len(files)} DXF selected / выбрано')
    def choose_files():
        values=filedialog.askopenfilenames(title='Choose DXF files',filetypes=[('DXF','*.dxf *.DXF'),('All files','*.*')])
        if values:replace_paths(values)
    def choose_folder():
        v=filedialog.askdirectory(title='Choose DXF folder')
        if v:
            try:
                selected,skipped=collect_directory(v);replace_paths(selected)
                if skipped:status.set(f'{len(files)} DXF; skipped nonregular: {skipped}')
            except (OSError,ValueError) as ex:messagebox.showerror('Folder / Папка',str(ex))
    choose_btn=ttk.Button(selectrow,text='DXF files / Файлы…',command=choose_files);choose_btn.pack(side='left',padx=(0,8))
    folder_btn=ttk.Button(selectrow,text='Folder / Папка…',command=choose_folder);folder_btn.pack(side='left')
    controls=ttk.LabelFrame(frame,text='Thresholds / Пороги',padding=12);controls.pack(fill='x',pady=8)
    ttk.Label(controls,text='Gap / Зазор, mm').grid(row=0,column=0,sticky='w')
    gap_entry=ttk.Entry(controls,textvariable=gap,width=12);gap_entry.grid(row=0,column=1,padx=10,sticky='w')
    ttk.Label(controls,text='Min clearance / Перемычка, mm').grid(row=1,column=0,sticky='w',pady=8)
    clearance_entry=ttk.Entry(controls,textvariable=clearance,width=12);clearance_entry.grid(row=1,column=1,padx=10,sticky='w')
    ttk.Label(controls,text='Optional / Необязательно').grid(row=1,column=2,sticky='w')
    def load_preset():
        path=filedialog.askopenfilename(title='Local JSON threshold profile',filetypes=[('JSON','*.json')])
        if path:
            try:
                v=load_profile(path);gap.set(str(v['gap_mm']));clearance.set('' if v['min_clearance_mm'] is None else str(v['min_clearance_mm']));profile.set(v['name'])
            except (ValueError,OSError) as exc:messagebox.showerror('Profile / Профиль',str(exc))
    profile_btn=ttk.Button(controls,text='Load JSON profile…',command=load_preset);profile_btn.grid(row=2,column=0,sticky='w')
    ttk.Label(controls,textvariable=profile).grid(row=2,column=1,columnspan=2,sticky='w')
    progressbar=ttk.Progressbar(frame,maximum=1);progressbar.pack(fill='x',pady=(8,4))
    ttk.Label(frame,textvariable=status,wraplength=730).pack(anchor='w')
    actions=ttk.Frame(frame);actions.pack(fill='x',pady=8)
    def enable(active):
        for widget in (choose_btn,folder_btn,gap_entry,clearance_entry,profile_btn,run_btn):
            widget.configure(state='normal' if active else 'disabled')
    def start():
        nonlocal running,result_dir
        if not files:messagebox.showwarning('DXF','Choose one or more files / Выберите DXF');return
        try:
            v=resolve_profile(gap=float(gap.get()),min_clearance=float(clearance.get()) if clearance.get().strip() else None)
        except ValueError as ex:messagebox.showerror('Threshold / Порог',str(ex));return
        parent=filedialog.askdirectory(title='Choose report parent folder / Папка для отчёта')
        if not parent:return
        result_dir=Path(parent)/('CAD-Preflight-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6])
        snapshot=list(files);destination=result_dir;running=True;enable(False);open_btn.configure(state='disabled')
        progressbar.configure(maximum=len(snapshot),value=0);status.set('Reviewing / Проверяю…')
        def worker():
            try:
                r=analyze_selection(snapshot,destination,v['gap_mm'],v['min_clearance_mm'],
                                     lambda d,t,n:events.put(('progress',d,t,n)))
                events.put(('done',r))
            except Exception as exc:
                events.put(('error',type(exc).__name__,str(exc)))
        threading.Thread(target=worker,daemon=True).start()
    def open_report():
        if result_dir and (result_dir/'index.html').is_file():
            webbrowser.open((result_dir/'index.html').resolve().as_uri())
    run_btn=ttk.Button(actions,text='Run review / Проверить',command=start);run_btn.pack(side='left',padx=(0,8))
    open_btn=ttk.Button(actions,text='Open report / Открыть отчёт',command=open_report,state='disabled');open_btn.pack(side='left')
    ttk.Label(frame,text='No production approval · No automatic repair. / Не разрешение на производство.',wraplength=730,style='Note.TLabel').pack(anchor='w',pady=(6,0))
    def poll():
        nonlocal running
        try:
            while True:
                event=events.get_nowait()
                if event[0]=='progress':
                    _,done,total,name=event;progressbar.configure(value=done)
                    status.set(f'{done}/{total} · {name}')
                elif event[0]=='done':
                    r=event[1];status.set(f'{r["files"]} files / файлов · Review / замечания: {r["review"]} · {result_dir}')
                    running=False;enable(True);open_btn.configure(state='normal')
                else:
                    running=False;enable(True);status.set(f'Error / Ошибка: {event[1]}')
                    messagebox.showerror('Review / Проверка',event[2])
        except queue.Empty:pass
        root.after(100,poll)
    def close():
        if running:messagebox.showinfo('Review / Проверка','Please wait for the review to finish / Дождитесь окончания проверки')
        else:root.destroy()
    root.protocol('WM_DELETE_WINDOW',close)
    if inputs:replace_paths(inputs)
    if smoke:
        root.update_idletasks()
        assert choose_btn.winfo_exists() and run_btn.winfo_exists() and listing.winfo_exists()
        assert open_btn.instate(['disabled'])
        root.destroy()
        print('GUI widget smoke test PASS')
        return
    root.after(100,poll);root.mainloop()
if __name__=='__main__':main()
