"""Award result data: the read-side of the (not-yet-built) Award Result
Agent module. See storage.py's docstring for exactly what exists today vs
what's still deferred.
"""

from .models import AwardResult
from .storage import DEFAULT_AWARDS_PATH, load_awards

__all__ = ["AwardResult", "load_awards", "DEFAULT_AWARDS_PATH"]
