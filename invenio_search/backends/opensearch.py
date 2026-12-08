# SPDX-FileCopyrightText: 2015-2024 CERN.
# SPDX-FileCopyrightText: 2022 TU Wien.
# SPDX-FileCopyrightText: 2026 Front Matter.
# SPDX-License-Identifier: MIT

"""Default backend: an OpenSearch or Elasticsearch cluster."""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from importlib.resources import files
from typing import Any

from .. import engine
from .base import SearchBackend


class OpenSearchBackend(SearchBackend):
    """Backend for an OpenSearch or Elasticsearch cluster.

    The client library is the one ``invenio_search.engine`` found at
    import time (``opensearch-py`` or ``elasticsearch``).
    """

    name = "opensearch"

    @property
    def distribution(self) -> str:
        """Distribution of the installed client library."""
        return engine.SEARCH_DISTRIBUTION.lower()

    @property
    def version(self) -> tuple[int, ...]:
        """Version of the installed client library."""
        return engine.search.VERSION

    def build_client(self) -> Any:
        """Build an OpenSearch or Elasticsearch client."""
        config = self.app.config
        client_config = config.get("SEARCH_CLIENT_CONFIG") or {}

        hosts = config.get("SEARCH_HOSTS")
        elastic_hosts = config.get("SEARCH_ELASTIC_HOSTS")
        if hosts is None and elastic_hosts is not None:
            warnings.warn(
                "The variable SEARCH_ELASTIC_HOSTS will be replaced by SEARCH_HOSTS",
                DeprecationWarning,
            )

        client_config.setdefault("hosts", hosts or elastic_hosts)
        return engine.SearchEngine(**client_config)

    def mappings_subfolder(self, module: str) -> str:
        """Return ``v<N>`` for Elasticsearch and ``os-v<N>`` for OpenSearch."""
        major = engine.search.VERSION[0]
        if engine.SEARCH_DISTRIBUTION == engine.ES:
            return f"v{major}"
        if engine.SEARCH_DISTRIBUTION == engine.OS:
            subfolder = f"os-v{major}"
            # Make sure that the OpenSearch mappings are in the folder.
            # The fallback can be removed after transition to OpenSearch.
            if not (files(module) / subfolder).is_dir():
                warnings.warn(
                    f"OpenSearch v{major} mappings files not found, falling back "
                    f"to Elasticsearch v7 mappings for module {module}. Please add "
                    f"the missing OpenSearch os-v{major} mappings."
                )
                return "v7"
            return subfolder
        # should never happen
        raise RuntimeError(f"Unknown search distribution {engine.SEARCH_DISTRIBUTION}")

    def is_compatible(
        self, cluster_distribution: str, cluster_version: Sequence[int]
    ) -> bool:
        """Same major version, or an OpenSearch v2 client with a v3 cluster."""
        if cluster_distribution != self.distribution:
            return False
        client_major = self.version[0]
        cluster_major = cluster_version[0]
        if self.distribution == "opensearch" and client_major == 2:
            # OpenSearch v2.x client is compatible with v2.x and v3.x clusters
            return cluster_major in (2, 3)
        return cluster_major == client_major
