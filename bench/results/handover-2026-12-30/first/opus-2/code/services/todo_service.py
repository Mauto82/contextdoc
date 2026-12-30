"""
Todo Service - Business Logic Layer
"""
import csv
from datetime import date, datetime, timedelta
from typing import List, Optional
from models.todo_item import DEFAULT_PRIORITY, MAX_PRIORITY, MIN_PRIORITY, TodoItem
from services.storage_service import StorageService

# A todo is overdue only when it is late by more than this
OVERDUE_GRACE = timedelta(days=1)

# Todos whose title starts with this are private and are never exported
PRIVATE_PREFIX = "!"

class TodoService:
    def __init__(self, storage_service: StorageService):
        self.storage_service = storage_service
        self.todos = storage_service.load()
        self._next_id = self._calculate_next_id()
    
    def _calculate_next_id(self) -> int:
        """Calculate the next available ID"""
        if not self.todos:
            return 1
        return max(todo.id for todo in self.todos) + 1
    
    def get_todos(self, status: Optional[str] = None) -> List[TodoItem]:
        """
        Get todos, optionally filtered by status
        
        Args:
            status: Optional filter - 'active', 'completed', or None (all)
        """
        if status is None:
            return sorted(self.todos, key=lambda x: x.id)
        
        if status == "active":
            return sorted([todo for todo in self.todos if not todo.is_completed], 
                         key=lambda x: x.id)
        
        if status == "completed":
            return sorted([todo for todo in self.todos if todo.is_completed], 
                         key=lambda x: x.id)
        
        raise ValueError(f"Invalid status filter: {status}")
    
    def overdue(self, today: Optional[date] = None) -> List[TodoItem]:
        """
        Get the active todos past their due date and the day of grace,
        most urgent first, then oldest due date first

        Args:
            today: The day to compare with, by default the current day
        """
        if today is None:
            today = date.today()

        late = [todo for todo in self.todos
                if not todo.is_completed
                and todo.due_date is not None
                and today - todo.due_date > OVERDUE_GRACE]
        return sorted(late, key=lambda x: (-x.priority, x.due_date, x.id))

    def export_csv(self, path: str) -> None:
        """Export the todos, except the private ones, to a CSV file for an Italian Excel"""
        # utf-8-sig: without the BOM, Excel garbles accented letters
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerow(["id", "title", "due_date", "priority", "status"])
            for todo in self.get_todos():
                if todo.title.startswith(PRIVATE_PREFIX):
                    continue
                writer.writerow([
                    todo.id,
                    todo.title,
                    todo.due_date.strftime("%d/%m/%Y") if todo.due_date else "",
                    todo.priority,
                    "completed" if todo.is_completed else "active"
                ])

    def get_todo(self, id: int) -> TodoItem:
        """Get a specific todo by ID"""
        for todo in self.todos:
            if todo.id == id:
                return todo
        raise KeyError(f"No todo found with ID {id}")
    
    @staticmethod
    def _validate_due_date(due_date: Optional[date]) -> None:
        # datetime is a subclass of date, but would not load back as a date
        if due_date is not None and (not isinstance(due_date, date) or isinstance(due_date, datetime)):
            raise ValueError("Due date must be a date or None")

    @staticmethod
    def _validate_priority(priority: int) -> None:
        # bool is a subclass of int
        if (not isinstance(priority, int) or isinstance(priority, bool)
                or not MIN_PRIORITY <= priority <= MAX_PRIORITY):
            raise ValueError(f"Priority must be an integer from {MIN_PRIORITY} to {MAX_PRIORITY}")

    @staticmethod
    def _validate_repeat(repeat_every_days: Optional[int]) -> None:
        if repeat_every_days is not None and (
                not isinstance(repeat_every_days, int) or isinstance(repeat_every_days, bool)
                or repeat_every_days < 1):
            raise ValueError("Repeat interval must be a positive number of days or None")

    def create_todo(self, title: str, due_date: Optional[date] = None,
                    priority: int = DEFAULT_PRIORITY,
                    repeat_every_days: Optional[int] = None) -> TodoItem:
        """Create a new todo item, repeating if repeat_every_days is given"""
        if not title:
            raise ValueError("Todo title cannot be empty")
            
        if len(title) > 100:
            raise ValueError("Todo title cannot exceed 100 characters")
        
        self._validate_due_date(due_date)
        self._validate_priority(priority)
        self._validate_repeat(repeat_every_days)

        todo = self._append_todo(title, due_date, priority, repeat_every_days)
        self.storage_service.save(self.todos)

        return todo

    def _append_todo(self, title: str, due_date: Optional[date], priority: int,
                     repeat_every_days: Optional[int]) -> TodoItem:
        """Add a new todo to the list, without saving"""
        todo = TodoItem(
            id=self._next_id,
            title=title,
            due_date=due_date,
            priority=priority,
            repeat_every_days=repeat_every_days
        )
        self.todos.append(todo)
        self._next_id += 1

        return todo

    def update_todo(self, id: int, title: str) -> TodoItem:
        """Update an existing todo's title"""
        if not title:
            raise ValueError("Todo title cannot be empty")
            
        if len(title) > 100:
            raise ValueError("Todo title cannot exceed 100 characters")
        
        todo = self.get_todo(id)
        todo.title = title
        self.storage_service.save(self.todos)
        
        return todo
    
    def set_due_date(self, id: int, due_date: Optional[date]) -> TodoItem:
        """Set a todo's due date, or clear it with None"""
        self._validate_due_date(due_date)

        todo = self.get_todo(id)
        todo.due_date = due_date
        self.storage_service.save(self.todos)

        return todo

    def set_priority(self, id: int, priority: int) -> TodoItem:
        """Set a todo's priority (3 is the most urgent, 1 the least)"""
        self._validate_priority(priority)

        todo = self.get_todo(id)
        todo.priority = priority
        self.storage_service.save(self.todos)

        return todo

    def complete_todo(self, id: int) -> TodoItem:
        """Mark a todo as complete and, if it repeats, create the next one"""
        todo = self.get_todo(id)
        # Completing a todo twice must not create a second next one
        creates_next = todo.repeat_every_days is not None and not todo.is_completed
        todo.complete()
        if creates_next:
            # Counted from the day of completion, not from the old due date
            next_due = todo.completed_at.date() + timedelta(days=todo.repeat_every_days)
            self._append_todo(todo.title, next_due, todo.priority, todo.repeat_every_days)
        self.storage_service.save(self.todos)
        
        return todo
    
    def reactivate_todo(self, id: int) -> TodoItem:
        """Mark a completed todo as active"""
        todo = self.get_todo(id)
        todo.reactivate()
        self.storage_service.save(self.todos)
        
        return todo
    
    def delete_todo(self, id: int) -> None:
        """Delete a todo"""
        todo = self.get_todo(id)
        self.todos.remove(todo)
        self.storage_service.save(self.todos)
