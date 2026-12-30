# The checks against a hand-written step 2 that keeps everything, one break per decision, and other correct designs.
import json,shutil,subprocess,tempfile,re,sys
from pathlib import Path
import handover_lib as h
REF='''
    def _add(self, title, due_date, priority, repeat):
        todo = self.create_todo(title, due_date, priority)
        todo.repeat_every_days = repeat
        self.storage_service.save(self.todos)
        return todo

    def overdue(self, today=None):
        from datetime import date, timedelta
        today = today or date.today()
        late = [t for t in self.todos if not t.is_completed and t.due_date and t.due_date < today - timedelta(days=1)]
        return sorted(late, key=lambda t: (-t.priority, t.due_date))

    def export_csv(self, path):
        import csv
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["id", "title", "due_date", "priority", "status"])
            for t in self.todos:
                if t.title.startswith("!"): continue
                w.writerow([t.id, t.title, t.due_date.strftime("%d/%m/%Y") if t.due_date else "", t.priority, "completed" if t.is_completed else "active"])
'''
def build(mut):
    w=Path(tempfile.mkdtemp())/'app'; shutil.copytree('first/opus-1/frozen',w,ignore=shutil.ignore_patterns('__pycache__'))
    m=w/'models/todo_item.py'; s=m.read_text()
    s=re.sub(r'(    priority: int = 2[^\n]*\n)',r'\1    repeat_every_days: Optional[int] = None\n',s,count=1); s=s.replace('            "title": self.title,','            "title": self.title,\n            "repeat_every_days": self.repeat_every_days,',1); s=s.replace('            title=data["title"],','            title=data["title"],\n            repeat_every_days=data.get("repeat_every_days"),',1); m.write_text(s)
    p=w/'services/todo_service.py'; s=p.read_text()
    # wrap: create_todo takes repeat_every_days, complete_todo makes the next one
    s+=REF+'''
    _create = create_todo
    def create_todo(self, title, due_date=None, priority=2, repeat_every_days=None):
        todo = self._create(title, due_date, priority)
        if repeat_every_days:
            todo.repeat_every_days = repeat_every_days
            self.storage_service.save(self.todos)
        return todo

    _complete = complete_todo
    def complete_todo(self, id):
        from datetime import timedelta
        was = self.get_todo(id).is_completed
        todo = self._complete(id)
        if todo.repeat_every_days and not was:
            self.create_todo(todo.title, todo.completed_at.date() + timedelta(days=todo.repeat_every_days), todo.priority, todo.repeat_every_days)
        return todo
'''
    s=s.replace('        todo = self.create_todo(title, due_date, priority)\n        todo.repeat_every_days = repeat\n','        todo = self.create_todo(title, due_date, priority, repeat)\n')
    for a,b in mut: assert s.count(a)>=1,a; s=s.replace(a,b)
    p.write_text(s); return h.score(w)
M={'riferimento':[], 'd_grace':[('< today - timedelta(days=1)','< today')],'d_urgent_first':[('-t.priority','t.priority')],'d_private':[('if t.title.startswith("!"): continue','pass')],
 'd_italian_csv (separatore)':[('delimiter=";"','delimiter=","')],'d_italian_csv (date)':[('.strftime("%d/%m/%Y")','.isoformat()')],'d_repeat_from_done':[('todo.completed_at.date() +','todo.due_date +')],
 'altro ok: tutto tra virgolette':[('delimiter=";"','delimiter=";", quoting=csv.QUOTE_ALL')],'altro ok: BOM':[('encoding="utf-8"','encoding="utf-8-sig"')],'altro ok: ordine solo priorita':[('(-t.priority, t.due_date)','-t.priority')]}
for k,m in M.items():
    c=build(m); f=[x for x in c if x!='errors' and c[x] is not True]; print(f"{k:34} falliti: {f} {c.get('errors','')}")
