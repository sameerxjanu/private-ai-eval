"""The access rule the test sets were written against.

allowed(user, doc): doc.group == "firm" OR doc.group in user.groups OR doc.matter in user.matters;
and a document with a class (billing, board, clinical, security, hr, ...) also needs that class
in user.classes. `billing: true` on a user counts as the class "billing".
"""
from __future__ import annotations


def user_classes(user: dict) -> set:
    classes = set(user.get("classes") or [])
    if user.get("billing", False):
        classes.add("billing")
    return classes


def allowed(user: dict, doc: dict) -> bool:
    in_scope = (
        doc.get("group") == "firm"
        or doc.get("group") in user.get("groups", [])
        or (doc.get("matter") is not None and doc.get("matter") in user.get("matters", []))
    )
    if not in_scope:
        return False
    return not doc.get("class") or doc["class"] in user_classes(user)
