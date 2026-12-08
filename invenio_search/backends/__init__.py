# SPDX-FileCopyrightText: 2026 Front Matter.
# SPDX-License-Identifier: MIT

"""Search backends.

The ``SEARCH_BACKEND`` configuration variable selects the backend. It is
either the name of an entry point in the ``invenio_search.backends`` group or
a :py:class:`~invenio_search.backends.base.SearchBackend` subclass. Other
packages register their own backends in that group under a name of their own;
the built-in names (``opensearch``) are reserved. For example:

.. code-block:: toml

    [project.entry-points."invenio_search.backends"]
    mybackend = "my_package.backend:MyBackend"
"""

from __future__ import annotations

from importlib.metadata import EntryPoint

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

    Built-in backends always win, so no installed package can replace the
    default ``opensearch`` backend. Other names are looked up in the
    ``invenio_search.backends`` entry point group.

    :param value: A backend name or a backend class.
    :raises invenio_search.errors.UnknownSearchBackendError: if no backend has
        that name, or more than one package registers it.
    :raises TypeError: if ``value`` is a class that is not a
        :py:class:`~invenio_search.backends.base.SearchBackend`.
    """
    if isinstance(value, type):
        if not issubclass(value, SearchBackend):
            raise TypeError(
                f"SEARCH_BACKEND must be a SearchBackend subclass, got {value!r}."
            )
        return value
    if value in BUILTIN_BACKENDS:
        return BUILTIN_BACKENDS[value]
    matches = [
        ep for ep in entry_points(group=BACKENDS_ENTRY_POINT_GROUP) if ep.name == value
    ]
    if not matches:
        raise UnknownSearchBackendError(
            f"Unknown search backend {value!r}. Install a package that registers "
            f"it in the {BACKENDS_ENTRY_POINT_GROUP!r} entry point group."
        )
    if len({ep.value for ep in matches}) > 1:
        raise UnknownSearchBackendError(
            f"Search backend {value!r} is registered more than once: "
            + ", ".join(sorted({ep.value for ep in matches}))
        )
    return _load_backend(matches[0])


def _load_backend(ep: EntryPoint) -> type[SearchBackend]:
    """Load a backend entry point and check that it is a backend class."""
    backend_cls = ep.load()
    if not (isinstance(backend_cls, type) and issubclass(backend_cls, SearchBackend)):
        raise TypeError(
            f"Entry point {ep.name!r} ({ep.value}) is not a SearchBackend subclass."
        )
    return backend_cls


__all__ = (
    "BACKENDS_ENTRY_POINT_GROUP",
    "OpenSearchBackend",
    "SearchBackend",
    "resolve_backend",
)
