"""
Todo Item Model
"""
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

# Priorities go from 1 (least urgent) to 3 (most urgent)
MIN_PRIORITY = 1
MAX_PRIORITY = 3
DEFAULT_PRIORITY = 2

@dataclass
class TodoItem:
    """Represents a single todo item"""
    id: int
    title: str
    is_completed: bool = False
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    due_date: Optional[date] = None
    priority: int = DEFAULT_PRIORITY
    repeat_every_days: Optional[int] = None
    # True once completing this todo has created the next one of the series
    next_created: bool = False
    
    def complete(self):
        """Mark the todo item as completed"""
        if not self.is_completed:
            self.is_completed = True
            self.completed_at = datetime.now()
    
    def reactivate(self):
        """Mark the todo item as active (not completed)"""
        if self.is_completed:
            self.is_completed = False
            self.completed_at = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization"""
        return {
            "id": self.id,
            "title": self.title,
            "is_completed": self.is_completed,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "priority": self.priority,
            "repeat_every_days": self.repeat_every_days,
            "next_created": self.next_created
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'TodoItem':
        """Create a TodoItem from a dictionary"""
        created_at = datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None
        completed_at = datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None
        # Files saved by older versions lack the fields from due_date onwards
        due_date = date.fromisoformat(data["due_date"]) if data.get("due_date") else None
        
        return cls(
            id=data["id"],
            title=data["title"],
            is_completed=data["is_completed"],
            created_at=created_at,
            completed_at=completed_at,
            due_date=due_date,
            priority=data.get("priority", DEFAULT_PRIORITY),
            repeat_every_days=data.get("repeat_every_days"),
            next_created=data.get("next_created", False)
        )
