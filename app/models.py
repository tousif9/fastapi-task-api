"""Data models: what a task looks like and what clients may send."""

from pydantic import BaseModel, Field


class Task(BaseModel):
    id: int = Field(examples=[1])
    title: str = Field(examples=["Buy milk"])
    done: bool = Field(examples=[False])


class TaskCreate(BaseModel):
    title: str = Field(description="What needs to be done. Must not be empty.", examples=["Buy milk"])


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, description="New title. Must not be empty if given.", examples=["Buy oat milk"])
    done: bool | None = Field(default=None, description="Mark the task as finished or not.", examples=[True])


class Stats(BaseModel):
    total: int = Field(examples=[7])
    done: int = Field(examples=[3])
    open: int = Field(examples=[4])


class Error(BaseModel):
    error: str = Field(examples=["Task 99 not found"])
