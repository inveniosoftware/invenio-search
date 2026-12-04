# SPDX-FileCopyrightText: 2026 Front Matter.
# SPDX-License-Identifier: MIT

"""Search backend selection tests."""

import pytest
from click.testing import CliRunner
from flask import Flask
from flask.cli import ScriptInfo

from invenio_search import InvenioSearch
from invenio_search.backends import OpenSearchBackend, SearchBackend, resolve_backend
from invenio_search.cli import index as cmd
from invenio_search.errors import UnknownSearchBackendError


class DummyIndices:
    """Records ``indices.*`` calls."""

    def __init__(self):
        """Initialize the call log."""
        self.calls = []

    def create(self, **kwargs):
        """Record an index creation."""
        self.calls.append(("create", kwargs))
        return {"acknowledged": True}

    def put_alias(self, **kwargs):
        """Record an alias creation."""
        self.calls.append(("put_alias", kwargs))
        return {"acknowledged": True}

    def exists(self, name):
        """No index exists."""
        return False


class DummyClient:
    """Client of :class:`DummyBackend`."""

    def __init__(self):
        """Initialize the client."""
        self.indices = DummyIndices()

    def info(self):
        """Report a fake server."""
        return {"version": {"number": "1.4.2", "distribution": "dummy"}}


class DummyBackend(SearchBackend):
    """Backend that keeps everything in memory."""

    name = "dummy"
    distribution = "dummy"
    version = (1, 0, 0)

    def build_client(self):
        """Return an in-memory client."""
        return DummyClient()

    def mappings_subfolder(self, module):
        """Reuse the OpenSearch 2 mappings of the mock module."""
        return "os-v2"


@pytest.fixture()
def dummy_app():
    """Application using the dummy backend."""
    app = Flask("testapp")
    app.config.update(TESTING=True, SEARCH_BACKEND=DummyBackend)
    InvenioSearch(app, entry_point_group_mappings=None)
    with app.app_context():
        yield app


def test_default_backend():
    app = Flask("testapp")
    ext = InvenioSearch(app)
    assert app.config["SEARCH_BACKEND"] == "opensearch"
    assert isinstance(ext.backend, OpenSearchBackend)


def test_resolve_backend():
    assert resolve_backend("opensearch") is OpenSearchBackend
    assert resolve_backend(DummyBackend) is DummyBackend
    with pytest.raises(UnknownSearchBackendError):
        resolve_backend("no-such-backend")


def test_dummy_backend_client(dummy_app):
    state = dummy_app.extensions["invenio-search"]
    assert isinstance(state.backend, DummyBackend)
    assert isinstance(state.client, DummyClient)
    assert state.cluster_distribution == "dummy"
    assert state.cluster_version == [1, 4, 2]
    assert state._get_mappings_module("mock_module.mappings") == (
        "mock_module.mappings.os-v2"
    )


def test_dummy_backend_check(dummy_app):
    runner = CliRunner()
    script_info = ScriptInfo(create_app=lambda: dummy_app)
    result = runner.invoke(cmd, ["check"], obj=script_info)
    assert result.exit_code == 0, result.output


def test_dummy_backend_create_index(dummy_app):
    state = dummy_app.extensions["invenio-search"]
    state.register_mappings("records", "mock_module.mappings")
    results = list(state.create())

    names = [name for name, _ in results]
    assert "records-default-v1.0.0" in names
    calls = state.client.indices.calls
    created = [kw["index"] for op, kw in calls if op == "create"]
    assert any(name.startswith("records-default-v1.0.0-") for name in created)
    assert all("mappings" in kw["body"] for op, kw in calls if op == "create")


@pytest.mark.parametrize(
    "client_version,cluster,cluster_version,expected",
    [
        ((2, 4, 2), "opensearch", [2, 19, 1], True),
        ((2, 4, 2), "opensearch", [3, 0, 0], True),
        ((2, 4, 2), "opensearch", [1, 3, 0], False),
        ((2, 4, 2), "elasticsearch", [2, 0, 0], False),
        ((1, 1, 0), "opensearch", [1, 3, 0], True),
        ((1, 1, 0), "opensearch", [2, 0, 0], False),
    ],
)
def test_opensearch_is_compatible(
    monkeypatch, client_version, cluster, cluster_version, expected
):
    backend = OpenSearchBackend(Flask("testapp"))
    monkeypatch.setattr(OpenSearchBackend, "distribution", "opensearch")
    monkeypatch.setattr(OpenSearchBackend, "version", client_version)
    assert backend.is_compatible(cluster, cluster_version) is expected
