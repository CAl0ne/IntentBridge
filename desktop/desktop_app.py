"""Native Windows companion. Isolated chat views; no browser or second prompt box."""
import argparse
import ctypes
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk, messagebox
import uuid

BASE = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
COLORS = {'bg':'#f5f5f5', 'surface':'#ffffff', 'text':'#242424', 'muted':'#616161',
          'blue':'#0f6cbd', 'line':'#e0e0e0', 'soft':'#ebf3fc', 'success':'#0e6b0e',
          'warning':'#835b00', 'error':'#b10e1c', 'hover':'#f0f0f0', 'primary_hover':'#115ea3',
          'nav':'#ebebeb', 'track':'#d1d1d1', 'warning_bg':'#fff8e8'}


from chat_data import session_id, read_state, pending, ChatCatalog, compose, delivery_label


class Companion(tk.Tk):
    palette=COLORS
    def __init__(self, session, folder, attached=False, follow_latest=True, preferences_path=None):
        super().__init__()
        self.session, self.folder = session_id(session) if session else None, Path(folder)
        self.catalog = ChatCatalog(self.folder)
        self.preferences_path = preferences_path
        self.follow_latest = tk.BooleanVar(value=follow_latest)
        self.chat_choices = []
        self.chat_signature = None
        self.incoming, self.board, self.progress = {}, {}, {}
        self.delivery = {}
        self.signature, self.read_error, self.tab, self.job = None, False, 'understanding', None
        self.expanded = set()
        self.attachment = None
        self.title('需求助手')
        self.configure(bg=COLORS['bg'])
        self.minsize(390, 580)
        self.geometry('480x790')
        self.option_add('*Font', ('Microsoft YaHei UI', 10))
        icon=BASE/'intake.ico'
        if not icon.exists():icon=Path(getattr(sys,'_MEIPASS',str(BASE)))/'intake.ico'
        if icon.exists():self.iconbitmap(str(icon))
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('Vertical.TScrollbar',background=COLORS['track'],troughcolor=COLORS['bg'],borderwidth=0,arrowsize=12)
        style.configure('Chat.TCombobox',padding=5,fieldbackground='white',foreground=COLORS['text'],arrowsize=14)
        self.make_layout()
        self.after_idle(self.attach if attached else self.dock)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.bind('<MouseWheel>', self.wheel)
        self.bind('<Escape>',lambda event:self.attachment.collapse() if self.attachment else None)
        for digit,key in [('1','understanding'),('2','questions'),('3','execution')]:
            self.bind('<Control-Key-'+digit+'>',lambda event,k=key:self.change_tab(k))
        self.poll()

    def label(self, parent, value='', size=10, color=None, bold=False, bg=None):
        label=tk.Label(parent, text=value, font=('Microsoft YaHei UI',size,'bold' if bold else 'normal'),
                       fg=color or COLORS['text'], bg=bg or parent.cget('bg'), justify='left', anchor='w',
                       wraplength=350, borderwidth=0, padx=0, pady=0)
        def wrap(event):
            # Only stretchable content wraps. Intrinsic-width labels must not
            # feed their requested width back into progressively narrower text.
            width=max(30,event.width) if label.pack_info().get('fill') in ('x','both') else 0
            if label.cget('wraplength')!=width:label.configure(wraplength=width)
        label.bind('<Configure>',wrap)
        return label

    def brand_mark(self,parent,size=32):
        mark=tk.Canvas(parent,width=size,height=size,bg=parent.cget('bg'),highlightthickness=0)
        mark.create_polygon(5,0,size-5,0,size,0,size,5,size,size-5,size,size,size-5,size,5,size,0,size,0,size-5,0,5,0,0,
                            smooth=True,splinesteps=16,fill=COLORS['blue'],outline='')
        mark.create_line(9,9,size-9,9,fill='white',width=2)
        mark.create_line(9,15,size-13,15,fill='white',width=2)
        mark.create_line(12,22,16,25,24,17,fill='white',width=2)
        return mark

    def button(self, parent, text, command, role='quiet', **kwargs):
        primary=role=='primary';base=COLORS['blue'] if primary else parent.cget('bg')
        options=dict(relief='flat',borderwidth=0,padx=12,pady=7,bg=base,
                     fg='white' if primary else COLORS['text'],activebackground=COLORS['primary_hover'] if primary else COLORS['hover'],
                     activeforeground='white' if primary else COLORS['text'],disabledforeground=COLORS['muted'],
                     highlightthickness=1,highlightbackground=base,highlightcolor=COLORS['blue'],takefocus=True,cursor='hand2')
        options.update(kwargs)
        button=tk.Button(parent,text=text,command=command,**options)
        def hover(event):
            if button.cget('state')!='disabled':
                button._base_bg=button.cget('bg')
                button.configure(bg=COLORS['primary_hover'] if button.cget('fg')=='white' else COLORS['hover'])
        def leave(event):
            if hasattr(button,'_base_bg'):button.configure(bg=button._base_bg)
        button.bind('<Enter>',hover);button.bind('<Leave>',leave)
        button.bind('<Return>',lambda event:button.invoke())
        return button

    def make_layout(self):
        header=tk.Frame(self,bg='white',padx=20,pady=12);header.pack(fill='x')
        self.brand_mark(header).pack(side='left',padx=(0,12))
        self.label(header,'需求助手',13,bold=True).pack(side='left')
        self.dock_button=self.button(header,'靠右',self.dock);self.dock_button.pack(side='right',padx=(6,0))
        self.attach_button=self.button(header,'贴附',self.attach);self.attach_button.pack(side='right',padx=(6,0))
        self.pinned=tk.BooleanVar()
        self.pin_button=tk.Checkbutton(header,text='置顶',variable=self.pinned,command=lambda:self.attributes('-topmost',self.pinned.get()),
            indicatoron=False,relief='flat',borderwidth=0,padx=10,pady=7,bg='white',fg=COLORS['muted'],
            selectcolor=COLORS['soft'],activebackground=COLORS['soft'],activeforeground=COLORS['blue'],
            highlightthickness=1,highlightbackground='white',highlightcolor=COLORS['blue'],takefocus=True,cursor='hand2')
        self.pin_button.pack(side='right')
        tk.Frame(self,bg=COLORS['line'],height=1).pack(fill='x')

        chats=tk.Frame(self,bg='white',padx=20,pady=8);chats.pack(fill='x')
        self.follow_button=tk.Checkbutton(chats,text='自动跟随',variable=self.follow_latest,command=self.toggle_follow,
            bg='white',activebackground='white',fg=COLORS['muted'],selectcolor='white',
            highlightthickness=0,font=('Microsoft YaHei UI',9),cursor='hand2')
        self.follow_button.pack(side='right',padx=(8,0))
        self.chat_picker=ttk.Combobox(chats,state='readonly',style='Chat.TCombobox',font=('Microsoft YaHei UI',9),width=12)
        self.chat_picker.pack(side='left',fill='x',expand=True)
        self.chat_picker.bind('<<ComboboxSelected>>',self.choose_chat)

        overview=tk.Frame(self,bg=COLORS['bg'],padx=22,pady=12);overview.pack(fill='x')
        self.task=self.label(overview,'等待聊天的任务',15,bold=True);self.task.pack(fill='x',pady=(0,10))
        row=tk.Frame(overview,bg=COLORS['bg']);row.pack(fill='x')
        self.signal=tk.Canvas(row,width=12,height=12,bg=COLORS['bg'],highlightthickness=0);self.signal.pack(side='left',padx=(0,6))
        self.status=self.label(row,'等待同步',10,COLORS['blue'],True);self.status.pack(side='left')
        self.count=self.label(row,'尚未规划阶段',9,COLORS['muted']);self.count.pack(side='right')
        self.bar=tk.Canvas(overview,height=4,bg=COLORS['bg'],highlightthickness=0);self.bar.pack(fill='x',pady=(10,0))
        self.bar.bind('<Configure>',lambda event:self.draw_progress())
        self.action=self.label(overview,'',9,COLORS['muted']);self.action.pack(fill='x',pady=(8,0))
        self.flow=self.label(overview,'等待原话',9,COLORS['blue']);self.flow.pack(fill='x',pady=(5,0))

        navigation=tk.Frame(self,bg=COLORS['bg'],padx=20,pady=0);navigation.pack(fill='x',pady=(0,14))
        tabs=tk.Frame(navigation,bg=COLORS['nav'],padx=3,pady=3);tabs.pack(fill='x')
        self.tabs={};self.tab_labels={'understanding':'整理结果','questions':'需要补充','execution':'执行进度'}
        for column,(key,title) in enumerate([('understanding','整理结果'),('questions','需要补充'),('execution','执行进度')]):
            tabs.columnconfigure(column,weight=1,uniform='tabs')
            button=self.button(tabs,title,lambda k=key:self.change_tab(k));button.grid(row=0,column=column,sticky='ew',padx=1)
            self.tabs[key]=button

        footer=tk.Frame(self,bg='white');footer.pack(side='bottom',fill='x')
        tk.Frame(footer,bg=COLORS['line'],height=1).pack(fill='x')
        controls=tk.Frame(footer,bg='white',padx=20,pady=12);controls.pack(fill='x')
        self.copy_button=self.button(controls,'复制整理稿',self.copy,role='primary');self.copy_button.pack(side='right',padx=(12,0))
        self.copy_button.configure(bg=COLORS['blue'],fg='white',highlightbackground=COLORS['blue'])
        meta=tk.Frame(controls,bg='white');meta.pack(side='left',fill='x',expand=True)
        self.label(meta,'在 Codex 继续交流',9,COLORS['text']).pack(fill='x')
        self.updated=self.label(meta,'等候更新',8,COLORS['muted']);self.updated.pack(fill='x',pady=(3,0))
        scroll=tk.Frame(self,bg=COLORS['bg']);scroll.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(scroll,bg=COLORS['bg'],highlightthickness=0)
        scrollbar=ttk.Scrollbar(scroll,orient='vertical',command=self.canvas.yview);scrollbar.pack(side='right',fill='y')
        self.canvas.pack(side='left',fill='both',expand=True);self.canvas.configure(yscrollcommand=scrollbar.set)
        self.body=tk.Frame(self.canvas,bg=COLORS['bg'],padx=20,pady=0)
        self.body_id=self.canvas.create_window((0,0),window=self.body,anchor='nw')
        self.body.bind('<Configure>',lambda event:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>',lambda event:self.canvas.itemconfigure(self.body_id,width=event.width))

    def draw_progress(self):
        stages=self.progress.get('stages',[]);total=max(1,len(stages));width=self.bar.winfo_width()
        self.bar.delete('all')
        for i in range(total):
            color=COLORS['success'] if stages and stages[i]['status']=='done' else COLORS['blue'] if stages and stages[i]['status']=='running' else COLORS['track']
            self.bar.create_rectangle(i*width/total,0,(i+1)*width/total-(3 if i<total-1 else 0),4,fill=color,outline='')

    def wheel(self,event):
        self.canvas.yview_scroll(int(-event.delta/120),'units')

    def attach(self):
        if self.attachment:return
        from window_attachment import Attachment
        self.attachment=Attachment(self)

    def dock(self):
        # This controls only this program's window and does not inspect Codex UI.
        from ctypes import wintypes
        class MonitorInfo(ctypes.Structure):
            _fields_=[('cbSize',wintypes.DWORD),('rcMonitor',wintypes.RECT),('rcWork',wintypes.RECT),('dwFlags',wintypes.DWORD)]
        user32=ctypes.windll.user32
        user32.MonitorFromWindow.restype=wintypes.HMONITOR
        user32.MonitorFromWindow.argtypes=[wintypes.HWND,wintypes.DWORD]
        info=MonitorInfo();info.cbSize=ctypes.sizeof(info)
        monitor=user32.MonitorFromWindow(self.winfo_id(),2)
        user32.GetMonitorInfoW.argtypes=[wintypes.HMONITOR,ctypes.POINTER(MonitorInfo)]
        user32.GetMonitorInfoW(monitor,ctypes.byref(info))
        rect=info.rcWork
        width=min(480,rect.right-rect.left-32);height=min(790,rect.bottom-rect.top-32)
        x,y=rect.right-width-16,rect.top+16
        self.geometry(f'{width}x{height}{x:+d}{y:+d}')

    def card(self,title,text='',background='white',size=11):
        card=tk.Frame(self.body,bg=background,padx=16,pady=15);card.pack(fill='x',pady=(0,14))
        self.label(card,title,11,COLORS['text'],True).pack(fill='x',pady=(0,10))
        if text:self.label(card,text,size).pack(fill='x')
        return card

    def list_card(self,title,key,empty=''):
        items=self.board.get(key,[])
        if not items and not empty:return
        section=tk.Frame(self.body,bg=COLORS['bg']);section.pack(fill='x',pady=(5,17))
        self.label(section,title,11,bold=True).pack(fill='x',pady=(0,8))
        if not items:self.label(section,empty,10,COLORS['muted']).pack(fill='x')
        for index,item in enumerate(items):
            row=tk.Frame(section,bg=COLORS['bg']);row.pack(fill='x',pady=(0,8))
            dot=tk.Canvas(row,width=16,height=21,bg=COLORS['bg'],highlightthickness=0);dot.pack(side='left',anchor='n',padx=(0,5))
            if key=='acceptance':dot.create_rectangle(3,6,11,14,outline=COLORS['muted'],width=1)
            else:dot.create_oval(5,9,9,13,fill=COLORS['muted'],outline='')
            self.label(row,item,10).pack(side='left',fill='x',expand=True)

    def question_card(self,is_pending):
        question=self.board.get('question')
        if self.read_error:
            self.card('读取异常','当前聊天状态暂不可读。'+('下面保留本聊天上次成功读取的内容。' if self.board else '尚无本聊天的可用内容。')+'恢复后会自动更新。',COLORS['warning_bg'])
        elif is_pending:
            self.card('等待更新','收到新消息后，Codex 会重新整理理解和下一条问题。下方保留的内容可能属于上一轮。',COLORS['soft'])
        elif question:
            card=self.card('请在 Codex 补充',question['text'],COLORS['soft'],12)
            self.label(card,'为什么需要',9,COLORS['blue'],True).pack(fill='x',pady=(12,4))
            self.label(card,question['why'],10).pack(fill='x')
            if question.get('example'):
                self.label(card,'回答示例',9,COLORS['blue'],True).pack(fill='x',pady=(12,4))
                self.label(card,question['example'],10).pack(fill='x')
        elif self.tab=='questions' or not self.board:
            self.card('暂时无需补充' if self.board else '从 Codex 开始','有新的关键问题时会显示在这里。你也可以随时在 Codex 纠正当前理解。' if self.board else '在 Codex 描述任务，整理结果和需要补充的信息会同步到这里。')

    def render(self):
        is_pending=pending(self.incoming,self.board)
        self.task.configure(text=(self.board.get('title') or self.progress.get('title') or '等待所选聊天的任务') if self.session else '在 Codex 开始一个任务')
        stages=self.progress.get('stages',[]);complete=sum(s['status']=='done' for s in stages)
        self.count.configure(text=f'{complete} / {len(stages)} 阶段' if stages else '尚未规划阶段')
        self.draw_progress()
        phase=self.progress.get('status','running')
        state_color=COLORS['error'] if self.read_error or phase=='failed' else COLORS['warning'] if is_pending or phase=='waiting' else COLORS['success'] if phase=='done' else COLORS['blue']
        self.status.configure(text='读取异常' if self.read_error else '等待整理新消息' if is_pending else '等待整理结果' if not self.board else {'done':'已完成','waiting':'等待补充','failed':'遇到问题'}.get(phase,'正在进行'),fg=state_color)
        self.signal.delete('all');self.signal.create_oval(3,3,10,10,fill=state_color,outline='')
        action=('状态暂不可读，保留本聊天上次内容。' if self.board else '状态暂不可读，等待本聊天的数据。') if self.read_error else '正在整理新消息，完成后自动更新。' if is_pending else self.progress.get('action','')
        self.action.configure(text=action[:58]+'…' if len(action)>58 else action)
        self.flow.configure(text='需求流程 · '+('读取异常，等待恢复' if self.read_error else delivery_label(self.incoming,self.board,self.delivery)))
        times=[d.get('updatedAt','') for d in [self.incoming,self.board,self.progress,self.delivery]]
        try:updated=dt.datetime.fromisoformat(max(times)).astimezone().strftime('%m/%d %H:%M')
        except ValueError:updated='尚未同步'
        self.updated.configure(text=('跟随最近发言' if self.follow_latest.get() else '固定所选聊天')+' · '+updated)
        self.copy_button.configure(state='normal' if self.board and not is_pending and not self.read_error else 'disabled')
        self.copy_button.configure(bg=COLORS['blue'] if self.copy_button.cget('state')=='normal' else COLORS['nav'],highlightbackground=COLORS['blue'] if self.copy_button.cget('state')=='normal' else COLORS['nav'])
        self.copy_button._base_bg=self.copy_button.cget('bg')
        for key,button in self.tabs.items():
            label=self.tab_labels[key]+(' · 1' if key=='questions' and self.board.get('question') and not is_pending else '')
            button.configure(text=label,bg='white' if key==self.tab else COLORS['nav'],fg=COLORS['blue'] if key==self.tab else COLORS['muted'],
                             font=('Microsoft YaHei UI',10,'bold' if key==self.tab else 'normal'),highlightbackground='white' if key==self.tab else COLORS['nav'])
            button._base_bg=button.cget('bg')
        old_view=self.canvas.yview()[0]
        for child in self.body.winfo_children():child.destroy()
        if self.tab=='understanding':
            self.question_card(is_pending)
            if self.board.get('executionPrompt'):
                delivered=self.delivery.get('draftId')==self.board.get('draftId') and self.delivery.get('status') in {'sent','received'}
                self.card('上一版整理稿 · 等待更新' if is_pending else '标准化需求 · 已作为聊天消息发出' if delivered else '标准化需求 · 待作为聊天消息发送',self.board['executionPrompt'],size=10)
                if self.delivery.get('draftId')==self.board.get('draftId') and self.delivery.get('detail'):
                    self.label(self.body,self.delivery['detail'],9,COLORS['muted']).pack(fill='x',pady=(0,12))
            else:self.card('上次理解 · 等待更新' if is_pending else '整理后的需求',self.board.get('summary') or '尚未整理。保持在 Codex 对话即可。')
            if not self.board.get('question') and not is_pending and not self.read_error and self.board:
                self.label(self.body,'目前无需补充信息，继续在 Codex 交流即可。',9,COLORS['muted']).pack(fill='x',pady=(0,12))
            self.list_card('已经明确','facts');self.list_card('如何验收','acceptance');self.list_card('待验证的假设','assumptions')
            if self.incoming.get('original'):
                original=tk.Frame(self.body,bg=COLORS['bg']);original.pack(fill='x',pady=(0,16))
                shown=tk.BooleanVar(value='original' in self.expanded)
                content=self.label(original,self.incoming['original']+('\n[仅显示前 16000 字，完整原文保留在 Codex。]' if self.incoming.get('truncated') else ''),9,COLORS['muted'])
                def toggle():
                    if shown.get():self.expanded.add('original');content.pack(fill='x',pady=(8,0))
                    else:self.expanded.discard('original');content.pack_forget()
                tk.Checkbutton(original,text='查看你的原话',variable=shown,command=toggle,bg=COLORS['bg'],fg=COLORS['muted'],activebackground=COLORS['bg'],highlightcolor=COLORS['blue'],takefocus=True).pack(anchor='w')
                if shown.get():content.pack(fill='x',pady=(8,0))
        elif self.tab=='questions':
            self.question_card(is_pending)
            self.list_card('上次材料缺口 · 等待更新' if is_pending else '需要的材料与用途','needs')
            if self.board.get('teaching'):self.card('这次可以带走的方法',self.board['teaching'])
        else:
            self.card('当前动作',self.progress.get('action') or '尚未收到阶段计划。')
            if self.progress.get('blocker'):self.card('当前卡点',self.progress['blocker'],COLORS['warning_bg'])
            self.timeline(stages)
            self.label(self.body,'阶段完成数代表已完成的步骤，不代表耗时百分比。',9,COLORS['muted']).pack(fill='x')
        self.label(self.body,'所选聊天 '+self.session[:8] if self.session else '聊天首次发言后会出现在列表中',8,COLORS['muted']).pack(fill='x',pady=(16,12))
        self.update_idletasks();self.canvas.yview_moveto(old_view)
        if self.attachment:self.attachment.render()

    def timeline(self,stages):
        names={'done':'已完成','running':'进行中','waiting':'等待','failed':'异常','pending':'待开始'}
        area=tk.Frame(self.body,bg=COLORS['bg']);area.pack(fill='x',pady=(5,16))
        self.label(area,'任务阶段',11,bold=True).pack(fill='x',pady=(0,12))
        for index,stage in enumerate(stages):
            row=tk.Frame(area,bg=COLORS['bg']);row.pack(fill='x')
            state=stage['status'];color=COLORS['success'] if state=='done' else COLORS['blue'] if state=='running' else COLORS['warning'] if state=='waiting' else COLORS['error'] if state=='failed' else COLORS['muted']
            marker=tk.Canvas(row,width=30,height=54,bg=COLORS['bg'],highlightthickness=0);marker.pack(side='left',anchor='n',padx=(0,8))
            if index<len(stages)-1:marker.create_line(12,24,12,54,fill=COLORS['line'],width=2)
            marker.create_oval(3,3,23,23,fill='white' if state=='pending' else color,outline=color,width=1)
            if state=='done':marker.create_line(8,13,11,16,18,9,fill='white',width=2)
            else:marker.create_text(13,13,text=str(index+1),font=('Segoe UI',8,'bold'),fill=color if state=='pending' else 'white')
            text=tk.Frame(row,bg=COLORS['bg']);text.pack(side='left',fill='x',expand=True,pady=(1,12))
            self.label(text,stage['name'],10,bold=state=='running').pack(fill='x')
            self.label(text,names[state],9,color).pack(fill='x',pady=(3,0))

    def change_tab(self,key):
        self.tab=key;self.canvas.yview_moveto(0);self.render()

    def copy(self):
        try:self.clipboard_clear();self.clipboard_append(compose(self.board));self.update();self.updated.configure(text='已复制整理结果')
        except tk.TclError:self.updated.configure(text='剪贴板暂不可用，请重试')

    def save_view(self):
        if not self.preferences_path:return
        try:
            path=Path(self.preferences_path);path.parent.mkdir(parents=True,exist_ok=True)
            temporary=path.with_suffix('.tmp')
            temporary.write_text(json.dumps({'session':self.session,'followLatest':self.follow_latest.get()}),encoding='utf-8')
            temporary.replace(path)
        except OSError:self.updated.configure(text='本次选择已生效，暂未保存')

    def set_session(self, session):
        session=session_id(session) if session else None
        if self.session==session:return
        self.session=session
        # Never retain chat A's last-good snapshot when reading chat B fails.
        self.incoming,self.board,self.progress,self.delivery={},{},{},{}
        self.signature,self.read_error=None,False
        self.expanded.clear();self.canvas.yview_moveto(0)
        self.render();self.save_view()

    def refresh_chats(self):
        entries=self.catalog.refresh()
        if self.follow_latest.get() and self.catalog.latest():self.set_session(self.catalog.latest())
        choices=[(item['session'],item['label']) for item in entries]
        # UUIDv7 chats created close together can share the first eight chars.
        labels=[label for _,label in choices]
        duplicates={label for label in labels if labels.count(label)>1}
        choices=[(key,label.rsplit(' · ',1)[0]+' · '+key if label in duplicates else label) for key,label in choices]
        if self.session and not any(key==self.session for key,_ in choices):
            choices.append((self.session,'等待聊天数据 · '+self.session[:8]))
        signature=(tuple(choices),self.session)
        if signature!=self.chat_signature:
            self.chat_choices=choices
            self.chat_picker.configure(values=[label for _,label in choices])
            selected=next((index for index,(key,_) in enumerate(choices) if key==self.session),None)
            if selected is not None:self.chat_picker.current(selected)
            else:self.chat_picker.set('等待聊天发言')
            self.chat_signature=signature

    def choose_chat(self,event=None):
        selected=self.chat_picker.get()
        session=next((key for key,label in self.chat_choices if label==selected),None)
        if session:self.select_chat(session)

    def select_chat(self,session):
        self.follow_latest.set(False);self.set_session(session);self.save_view();self.refresh_now()

    def toggle_follow(self):
        self.save_view();self.refresh_now()

    def refresh_now(self):
        if self.job:self.after_cancel(self.job);self.job=None
        self.poll();self.render()

    def chat_menu(self,widget):
        if getattr(self,'chat_popup',None):self.chat_popup.destroy()
        menu=tk.Menu(self,tearoff=False)
        self.chat_popup=menu
        menu.add_checkbutton(label='自动跟随最近发言',variable=self.follow_latest,command=self.toggle_follow)
        menu.add_separator()
        for session,label in self.chat_choices:
            menu.add_command(label=('✓ ' if session==self.session else '')+label,command=lambda key=session:self.select_chat(key))
        if not self.chat_choices:menu.add_command(label='聊天发言后会出现在这里',state='disabled')
        try:menu.tk_popup(widget.winfo_rootx(),widget.winfo_rooty()+widget.winfo_height())
        finally:menu.grab_release()

    def poll(self):
        try:
            self.refresh_chats()
            if not self.session:
                self.render()
                self.job=self.after(1000,self.poll)
                return
            files=[self.folder/(self.session+s) for s in ['.input.json','.intake.json','.json','.delivery.json']]
            signature=tuple((p.stat().st_mtime_ns,p.stat().st_size) if p.exists() else None for p in files)
            if signature != self.signature or self.read_error:
                incoming,board,progress,delivery=[read_state(p) for p in files]
                # Validate display collections before replacing a known good snapshot.
                for data,keys in [(incoming,['original','revision','updatedAt']),(board,['title','summary','inputRevision','updatedAt','teaching','executionPrompt','draftId','executionState']),(progress,['title','action','blocker','status','updatedAt']),(delivery,['inputRevision','draftId','status','updatedAt','detail'])]:
                    if any(not isinstance(data.get(k,''),str) for k in keys):raise ValueError('Invalid display text')
                for key in ['facts','acceptance','assumptions','needs']:
                    if not isinstance(board.get(key,[]),list) or any(not isinstance(x,str) for x in board.get(key,[])):raise ValueError('Invalid board list')
                if board.get('question') and (not isinstance(board['question'],dict) or not all(isinstance(board['question'].get(k,''),str) for k in ['text','why','example'])):raise ValueError('Invalid question')
                for stage in progress.get('stages',[]):
                    if stage.get('status') not in {'done','running','waiting','failed','pending'} or not isinstance(stage.get('name'),str):raise ValueError('Invalid stage')
                if delivery and delivery.get('status') not in {'prepared','sent','received','failed','uncertain'}:raise ValueError('Invalid delivery state')
                self.incoming,self.board,self.progress=incoming,board,progress
                self.delivery=delivery
                self.signature,self.read_error=signature,False;self.render()
        except (OSError,ValueError,TypeError,KeyError,AttributeError,tk.TclError):
            if not self.read_error:self.read_error=True;self.render()
        self.job=self.after(1000,self.poll)

    def close(self):
        if self.attachment:self.attachment.stop()
        if self.job:self.after_cancel(self.job)
        self.destroy()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--session')
    parser.add_argument('--data-dir',type=Path)
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--standalone',action='store_true',help='Open the independent window instead of the attached toolbar')
    args=parser.parse_args()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('TaskIntake.Desktop.08')
    except (AttributeError,OSError):pass
    if args.self_test:
        import tempfile
        from window_attachment import NativeWindows,placement,BAR_HEIGHT
        NativeWindows()
        assert placement((0,0,1280,900),(0,0,1920,1080))[0][3]==BAR_HEIGHT
        assert pending({'revision':'new'},{'inputRevision':'old'})
        assert not pending({'revision':'new'},{'inputRevision':'new'})
        assert 'API.ts' in compose({'summary':'保留 API.ts','facts':['MUST NOT: 修改数据']})
        try:session_id('../other');raise AssertionError('invalid session accepted')
        except ValueError:pass
        with tempfile.TemporaryDirectory() as folder:
            app=Companion('11111111-1111-4111-8111-111111111111',folder)
            app.withdraw();app.update();app.close()
        return
    config=read_state(BASE/'desktop.json')
    home=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))
    folder=args.data_dir or home/'hooks/codex-task-intake/progress-data'
    preferences_path=folder/'desktop-view.json'
    try:preferences=read_state(preferences_path)
    except (OSError,ValueError):preferences={}
    session=args.session or preferences.get('session') or config.get('session')
    if session:session=session_id(session)
    follow_latest=preferences.get('followLatest',True) is not False
    ctypes.windll.kernel32.CreateMutexW.restype=ctypes.c_void_p
    identity=hashlib.sha256(str(folder.resolve()).casefold().encode('utf-8')).hexdigest()[:24]
    mutex=ctypes.windll.kernel32.CreateMutexW(None,False,'Local\\TaskIntakeDesktop-'+identity)
    if ctypes.windll.kernel32.GetLastError()==183:
        root=tk.Tk();root.withdraw();messagebox.showinfo('需求助手','窗口已经打开，请从任务栏切回需求助手，在聊天列表中切换。');root.destroy();return
    try:Companion(session,folder,attached=not args.standalone,follow_latest=follow_latest,preferences_path=preferences_path).mainloop()
    finally:
        ctypes.windll.kernel32.CloseHandle.argtypes=[ctypes.c_void_p]
        ctypes.windll.kernel32.CloseHandle(mutex)


if __name__=='__main__':
    try:main()
    except Exception as error:
        if '--self-test' in sys.argv:raise
        root=tk.Tk();root.withdraw();messagebox.showerror('需求助手','无法打开：'+str(error));root.destroy();sys.exit(1)
