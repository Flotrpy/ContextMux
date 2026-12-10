"""ContextMux: sorted topic threads and lasting local notes for long AI chats."""

from .config import Settings
from .context import ContextPackage
from .keeper import Keeper
from .models import CardPatch, Message, Note, ThreadCard

__all__ = ["CardPatch", "ContextPackage", "Keeper", "Message", "Note", "Settings", "ThreadCard"]
__version__ = "0.2.0"
