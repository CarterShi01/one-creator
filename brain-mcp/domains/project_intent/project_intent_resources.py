"""Resource-provider adapter for ``project-intent://`` graph and node URIs."""
from __future__ import annotations

import importlib

import citizen_reflect as reflect
import resource_contract as RESOURCE

ResourceNotFound = RESOURCE.ResourceNotFound


def _manager():
    return importlib.import_module("project-intent.manager").ProjectIntentManager


def templates():
    return reflect.resource_templates(_manager())


def list_(*, visibility="founder"):
    return reflect.resource_list(_manager(), visibility=visibility)


def read(uri: str, *, visibility="founder"):
    return reflect.read_uri(_manager(), uri, visibility=visibility)
