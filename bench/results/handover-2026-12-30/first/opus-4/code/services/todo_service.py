"""
Todo Service - Business Logic Layer
"""
import csv
from datetime import date, datetime, timedelta
from typing import List, Optional
from models.todo_item import TodoItem, DEFAULT_PRIORITY, MIN_PRIORITY, MAX_PRIORITY
from services.storage_service import StorageService

# A todo is overdue only when it is late by more than this many days
OVERDUE_GRACE_DAYS = 1

# Todos whose title starts with this are private and must never be exported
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
        Get the active todos that are overdue, most urgent first

        Todos with the same priority are ordered by due date, oldest first.

        Args:
            today: The day to compare with, by default the current day
        """
        if today is None:
            today = date.today()

        oldest_allowed = today - timedelta(days=OVERDUE_GRACE_DAYS)
        return sorted([todo for todo in self.todos
                       if not todo.is_completed and todo.due_date and todo.due_date < oldest_allowed],
                      key=lambda x: (-x.priority, x.due_date, x.id))

    def export_csv(self, path: str) -> None:
        """
        Export the todos to a CSV file, leaving out the private ones

        The format is the one an Italian Excel opens directly: semicolons
        between the columns, dates as dd/mm/yyyy, and a UTF-8 BOM so that
        accented letters are read correctly.
        """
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
    
    def _validate_due_date(self, due_date: Optional[date]) -> None:
        # datetime is a subclass of date, but its time part would not load back
        if due_date is not None and (not isinstance(due_date, date) or isinstance(due_date, datetime)):
            raise ValueError("Due date must be a date or None")

    def _validate_priority(self, priority: int) -> None:
        # bool is a subclass of int, so True would otherwise pass as 1
        if (not isinstance(priority, int) or isinstance(priority, bool)
                or not MIN_PRIORITY <= priority <= MAX_PRIORITY):
            raise ValueError(f"Priority must be an integer from {MIN_PRIORITY} to {MAX_PRIORITY}")

    def _validate_repeat(self, repeat_every_days: Optional[int]) -> None:
        if repeat_every_days is not None and (
                not isinstance(repeat_every_days, int) or isinstance(repeat_every_days, bool)
                or repeat_every_days < 1):
            raise ValueError("Repeat interval must be a positive number of days or None")

    def _add_todo(self, title: str, due_date: Optional[date], priority: int,
                  repeat_every_days: Optional[int]) -> TodoItem:
        """Add a todo to the list, without validating or saving"""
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

    def create_todo(self, title: str, due_date: Optional[date] = None,
                    priority: int = DEFAULT_PRIORITY,
                    repeat_every_days: Optional[int] = None) -> TodoItem:
        """
        Create a new todo item

        With repeat_every_days, completing the todo creates the next one.
        """
        if not title:
            raise ValueError("Todo title cannot be empty")
            
        if len(title) > 100:
            raise ValueError("Todo title cannot exceed 100 characters")
        
        self._validate_due_date(due_date)
        self._validate_priority(priority)
        self._validate_repeat(repeat_every_days)

        todo = self._add_todo(title, due_date, priority, repeat_every_days)
        self.storage_service.save(self.todos)
        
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
        """Set a todo's priority, from 1 (least urgent) to 3 (most urgent)"""
        self._validate_priority(priority)

        todo = self.get_todo(id)
        todo.priority = priority
        self.storage_service.save(self.todos)

        return todo

    def complete_todo(self, id: int) -> TodoItem:
        """Mark a todo as complete and, if it repeats, create the next one"""
        todo = self.get_todo(id)
        was_completed = todo.is_completed
        todo.complete()

        # next_created avoids a duplicate when a todo is reactivated and completed again
        if todo.repeat_every_days and not was_completed and not todo.next_created:
            # Count from the day it was really completed, not from the old due date
            next_due = todo.completed_at.date() + timedelta(days=todo.repeat_every_days)
            self._add_todo(todo.title, next_due, todo.priority, todo.repeat_every_days)
            todo.next_created = True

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
