"""Delegate the WorkItem Resource surface to domain reflection."""

from __future__ import annotations

import citizen_reflect as reflect
import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound


def _manager():
    from workitem.manager import WorkItemManager
    return WorkItemManager


def templates():
    return reflect.resource_templates(_manager())


def list_(*, visibility="scoped"):
    return reflect.resource_list(_manager(), visibility=visibility)


def read(uri: str, *, visibility="scoped"):
    return reflect.read_uri(_manager(), uri, visibility=visibility)
