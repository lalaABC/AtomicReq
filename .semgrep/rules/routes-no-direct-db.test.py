from typing import Any

from app.models import AppUser
from sqlmodel import select

session: Any = None
user_id: Any = None
user_service: Any = None


def get_session() -> Any:
    return None


def Depends(dependency: Any) -> Any:
    return dependency


_SESSION_DEPENDENCY = Depends(get_session)


# ruleid: routes-no-direct-db
rows = session.exec(select(AppUser)).all()

# ruleid: routes-no-direct-db
session.add(AppUser(email="a@b.c"))

# ruleid: routes-no-direct-db
session.commit()

# ruleid: routes-no-direct-db
user = session.get(AppUser, user_id)

# ruleid: routes-no-direct-db
session.delete(user)

# ruleid: routes-no-direct-db
session.refresh(user)

# ruleid: routes-no-direct-db
value = session.scalar(select(AppUser.email))


# ok
def get_current_session(session=_SESSION_DEPENDENCY):
    return session


# ok
def ok_call_service(session, payload):
    return user_service.create(session, payload)


# ok
def ok_collections(cache, items, extra):
    value = cache.get("k")
    cache["k2"] = 1
    items.append(extra)
    bag = set()
    bag.add(1)
    return value, items, bag
