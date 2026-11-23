"""System instance component: this OC's own address and update."""

from .api import InstanceAddressAPI, InstanceUpdateAPI
from .application import AddressRejected, InstanceAddress, InstanceUpdate, UpdateRejected

__all__ = [
    "AddressRejected", "InstanceAddress", "InstanceAddressAPI", "InstanceUpdate",
    "InstanceUpdateAPI", "UpdateRejected",
]
