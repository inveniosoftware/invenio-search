# SPDX-FileCopyrightText: 2026 Front Matter.
# SPDX-License-Identifier: MIT

"""Base class for search backends.

A search backend decides which client Invenio-Search talks to, where modules'
mappings and templates are loaded from, and how the server version is checked.

Every backend's client must implement the subset of the
``opensearchpy.OpenSearch`` API that Invenio uses: ``search``,
``count``, ``index``, ``get``, ``delete``, ``bulk``, ``info``,
``indices.*`` and ``cluster.*``. Queries are still built with the
``dsl`` package exported by ``invenio_search.engine``, and the
client receives them as plain JSON.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, ClassVar

from flask import Flask


class SearchBackend:
    """Base class for search backends.

    Subclasses must set :py:attr:`name` and implement :py:meth:`build_client`,
    :py:meth:`mappings_subfolder`, :py:attr:`distribution` and
    :py:attr:`version`.
    """

    name: ClassVar[str] = ""
    """Name used in the ``SEARCH_BACKEND`` configuration variable."""

    capabilities: ClassVar[frozenset[str]] = frozenset()
    """Optional features the backend supports.

    Known values: ``templates``, ``component_templates``,
    ``index_templates``, ``scroll``, ``pit``.
    """

    def __init__(self, app: Flask) -> None:
        """Bind the backend to a Flask application."""
        self.app = app

    @property
    def distribution(self) -> str:
        """Lower-case distribution the client was installed for.

        :py:meth:`is_compatible` compares it with the distribution the server
        reports.
        """
        raise NotImplementedError

    @property
    def version(self) -> tuple[int, ...]:
        """Version of the client library, e.g. ``(2, 4, 2)``."""
        raise NotImplementedError

    def build_client(self) -> Any:
        """Build the client for the bound application."""
        raise NotImplementedError

    def mappings_subfolder(self, module: str) -> str:
        """Return the subfolder of ``module`` holding mappings and templates.

        :param module: Name of the package registered through the
            ``invenio_search.mappings`` or ``invenio_search.*templates``
            entry point groups.
        """
        raise NotImplementedError

    def cluster_info(self, client: Any) -> tuple[str, list[int]]:
        """Return the distribution and version that the server reports.

        The default reads the ``info()`` response of an
        OpenSearch-compatible client.
        """
        version = client.info()["version"]
        # OpenSearch provides a "distribution" field containing "opensearch".
        # Elasticsearch doesn't (checked 7.10.2, 7.11.2, 7.17.5, 8.3.1).
        distribution = version.get("distribution", "elasticsearch")
        return distribution, [int(x) for x in version["number"].split(".")]

    def is_compatible(
        self, cluster_distribution: str, cluster_version: Sequence[int]
    ) -> bool:
        """Return whether the client can talk to the given server.

        The default requires the same distribution and the same major version.

        :param cluster_distribution: Distribution the server reports.
        :param cluster_version: Version the server reports, e.g. ``[2, 19, 1]``.
        """
        return (
            cluster_distribution == self.distribution
            and cluster_version[0] == self.version[0]
        )
