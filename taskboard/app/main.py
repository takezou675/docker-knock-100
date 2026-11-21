import json
import os
from typing import Annotated

import redis
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Task, get_session

REDIS_URL = os.environ.get("REDIS_URL", "redis://cache:6379/0")
cache = redis.Redis.from_url(REDIS_URL, decode_responses=True)
app = FastAPI(title="taskboard")
DB = Annotated[Session, Depends(get_session)]


class TaskIn(BaseModel):
    title: str
    done: bool = False


def to_dict(task):
    return {"id": task.id, "title": task.title, "done": task.done}


def find(session, task_id):
    task = session.get(Task, task_id)
    if task is None:
        raise HTTPException(404, "task not found")
    return task


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/tasks")
def list_tasks(session: DB):
    cached = cache.get("tasks")
    if cached is not None:
        return json.loads(cached)
    query = select(Task).order_by(Task.id)
    tasks = [to_dict(t) for t in session.scalars(query)]
    cache.set("tasks", json.dumps(tasks), ex=30)
    return tasks


@app.post("/tasks", status_code=201)
def create_task(body: TaskIn, session: DB):
    task = Task(title=body.title, done=body.done)
    session.add(task)
    session.commit()
    cache.delete("tasks")
    return to_dict(task)


@app.put("/tasks/{task_id}")
def update_task(task_id: int, body: TaskIn, session: DB):
    task = find(session, task_id)
    task.title, task.done = body.title, body.done
    session.commit()
    cache.delete("tasks")
    return to_dict(task)


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, session: DB):
    session.delete(find(session, task_id))
    session.commit()
    cache.delete("tasks")
