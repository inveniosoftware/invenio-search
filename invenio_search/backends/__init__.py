# SPDX-FileCopyrightText: 2026 Front Matter.
# SPDX-License-Identifier: MIT

"""Search backends.

The ``SEARCH_BACKEND`` configuration variable selects the backend. It is
either the name of an entry point in the ``invenio_search.backends`` group or
a :py:class:`~invenio_search.backends.base.SearchBackend` subclass. Other
packages register their own backends in that group, for example:

.. code-block:: toml

    [project.entry-points."invenio_search.backends"]
    mybackend = "my_package.backend:MyBackend"
"""

from __future__ import annotations

from invenio_base.utils import entry_points

from ..errors import UnknownSearchBackendError
from .base import SearchBackend
from .opensearch import OpenSearchBackend

BACKENDS_ENTRY_POINT_GROUP = "invenio_search.backends"

BUILTIN_BACKENDS: dict[str, type[SearchBackend]] = {
    OpenSearchBackend.name: OpenSearchBackend,
}


def resolve_backend(value: str | type[SearchBackend]) -> type[SearchBackend]:
    """Return the backend class for a ``SEARCH_BACKEND`` value.

    Entry points take precedence over the built-in backends, so a package can
    replace the default ``opensearch`` backend.

    :param value: A backend name or a backend class.
    :raises invenio_search.errors.UnknownSearchBackendError: if no backend has that name.
    """
    if isinstance(value, type):
        return value
    for ep in entry_points(group=BACKENDS_ENTRY_POINT_GROUP):
        if ep.name == value:
            return ep.load()
    try:
        return BUILTIN_BACKENDS[value]
    except KeyError:
        raise UnknownSearchBackendError(
            "Unknown search backend {!r}. Install a package that registers it in "
            "the {!r} entry point group.".format(value, BACKENDS_ENTRY_POINT_GROUP)
        ) from None


__all__ = (
    "BACKENDS_ENTRY_POINT_GROUP",
    "OpenSearchBackend",
    "SearchBackend",
    "resolve_backend",
)
