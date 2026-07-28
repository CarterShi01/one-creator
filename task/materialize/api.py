"""The only public import boundary for the Task protocol domain."""

import os
import subprocess
import sys

from .model.a2a_contract import (
    ContractError,
    load_contract,
    load_protocol_artifact,
    validate_core_document,
)
from .model.backend_port import BackendObservation, BackendSubmission, TaskBackendPort
from .model.extension import (
    EXTENSION_URI,
    ExtensionValidationError,
    load_extension_schema,
    validate_dependency_graph,
    validate_extension,
    validate_extension_placement,
    validate_task_document,
)


HERE = os.path.dirname(os.path.abspath(__file__))
TASK_DIR = os.path.dirname(HERE)
REPO_DIR = os.path.dirname(TASK_DIR)


def compile_contract(proto_path=None, allow_network=False, check=False):
    script = os.path.join(HERE, "compile", "gen-contracts.py")
    command = [sys.executable, script]
    if proto_path:
        command.extend(["--proto", proto_path])
    if allow_network:
        command.append("--fetch")
    if check:
        command.append("--check")
    result = subprocess.run(command, capture_output=True, text=True)
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def check():
    script = os.path.join(HERE, "model", "validate_task_plane.py")
    result = subprocess.run([sys.executable, script], capture_output=True, text=True)
    return result.returncode, (result.stdout or "") + (result.stderr or "")


__all__ = [
    "BackendObservation",
    "BackendSubmission",
    "ContractError",
    "EXTENSION_URI",
    "ExtensionValidationError",
    "TaskBackendPort",
    "check",
    "compile_contract",
    "load_contract",
    "load_extension_schema",
    "load_protocol_artifact",
    "validate_core_document",
    "validate_dependency_graph",
    "validate_extension",
    "validate_extension_placement",
    "validate_task_document",
]
