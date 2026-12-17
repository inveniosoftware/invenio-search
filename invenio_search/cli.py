# SPDX-FileCopyrightText: 2015-2025 CERN.
# SPDX-FileCopyrightText: 2022 TU Wien.
# SPDX-FileCopyrightText: 2025-2026 Graz University of Technology.
# SPDX-License-Identifier: MIT

"""Click command-line interface for managing search indexes."""

import json
import sys
from functools import wraps

import click
from flask.cli import with_appcontext

from .engine import SEARCH_DISTRIBUTION, search
from .proxies import current_search, current_search_client


def abort_if_false(ctx, param, value):
    """Abort command if value is False."""
    if not value:
        ctx.abort()


def search_version_check(f):
    """Decorator to check the version of the search engine."""

    @wraps(f)
    def inner(*args, **kwargs):
        # NOTE: here we want to compare the *actual* versions of the library and search
        distribution_of_client = SEARCH_DISTRIBUTION.lower()
        distribution_of_cluster = current_search.cluster_distribution

        if distribution_of_client != distribution_of_cluster:
            raise click.ClickException(
                "Search distribution mismatch. Invenio was installed with "
                f"{distribution_of_client} support, but the cluster runs {distribution_of_cluster}."
            )

        major_version_of_client = search.VERSION[0]
        major_version_of_cluster = current_search.cluster_version[0]

        is_opensearch_v2_client = (
            distribution_of_client == "opensearch" and major_version_of_client == 2
        )
        is_compatible = (
            (major_version_of_cluster == major_version_of_client)
            or
            # OpenSearch v2.x client is compatible with both v2.x and v3.x
            # cluster versions
            (is_opensearch_v2_client and major_version_of_cluster in (2, 3))
        )

        if not is_compatible:
            raise click.ClickException(
                f"{distribution_of_client} version mismatch. Invenio was installed with "
                f"{distribution_of_client} v{major_version_of_client}.x support, but the cluster runs "
                f"{distribution_of_cluster} v{major_version_of_cluster}.x."
            )
        return f(*args, **kwargs)

    return inner


#
# Index management commands
#
@click.group()
def index():
    """Manage search indices."""


@index.command()
@with_appcontext
@search_version_check
def check():
    """Check search engine version."""
    click.secho("Checks passed", fg="green")


@index.command()
@click.option("--force", is_flag=True, default=False)
@click.option("--ignore-existing", is_flag=True, default=False)
@click.option("--idempotent", is_flag=True, default=False)
@with_appcontext
@search_version_check
def init(force, ignore_existing, idempotent):
    """Initialize registered aliases and mappings."""
    actions = [
        {
            "title": "Putting templates",
            "function": current_search.put_templates,
            "items": current_search.templates,
        },
        {
            "title": "Putting component templates",
            "function": current_search.put_component_templates,
            "items": current_search.component_templates,
        },
        {
            "title": "Putting index templates",
            "function": current_search.put_index_templates,
            "items": current_search.index_templates,
        },
        {
            "title": "Creating indexes",
            "function": current_search.create,
            "items": current_search.mappings,
        },
    ]
    for action in actions:
        if len(action["items"]) == 0:
            click.secho(
                "There is no need for '" + action["title"] + "' (no items specified)",
                fg="green",
                bold=True,
                file=sys.stderr,
            )
            continue

        click.secho(action["title"] + "...", fg="green", bold=True, file=sys.stderr)
        with click.progressbar(
            action["function"](
                ignore=[400] if force else None,
                ignore_existing=ignore_existing,
                idempotent=idempotent,
            ),
            length=len(action["items"]),
        ) as bar:
            for name, response in bar:
                bar.label = name


@index.command()
@click.option(
    "--yes-i-know",
    is_flag=True,
    callback=abort_if_false,
    expose_value=False,
    prompt="Do you know that you are going to destroy all indexes?",
)
@click.option("--force", is_flag=True, default=False)
@with_appcontext
@search_version_check
def destroy(force):
    """Destroy all indexes."""
    click.secho("Destroying indexes...", fg="red", bold=True, file=sys.stderr)
    with click.progressbar(
        current_search.delete(ignore=[400, 404] if force else None),
        length=len(current_search.mappings),
    ) as bar:
        for name, response in bar:
            bar.label = name


@index.command()
@click.argument("index_name")
@click.option("-b", "--body", type=click.File("r"), default=sys.stdin)
@click.option("--force", is_flag=True, default=False)
@click.option("--verbose", is_flag=True, default=False)
@with_appcontext
@search_version_check
def create(index_name, body, force, verbose):
    """Create a new index."""
    result = current_search_client.indices.create(
        index=index_name,
        body=json.load(body),
        ignore=[400] if force else None,
    )
    if verbose:
        click.echo(json.dumps(result))


@index.command()
@click.argument("index_name")
@click.option(
    "--check/--no-check", is_flag=True, default=True, help="allows non additions too"
)
@with_appcontext
@search_version_check
def update(index_name, check=True):
    """Update mappings of existing index."""
    current_search.update_mapping(index_name, check=check)
    click.secho(f"Mapping of index {index_name} updated successfully.", fg="green")


@index.command("list")
@click.option("-a", "--only-active", is_flag=True, default=False)
@click.option("--only-aliases", is_flag=True, default=False)
@click.option("--verbose", is_flag=True, default=False)
@with_appcontext
def list_cmd(only_active, only_aliases, verbose):
    """List indices."""

    def _tree_print(d, rec_list=None, verbose=False, indent=2):
        # Note that on every recursion rec_list is copied,
        # which might not be very effective for very deep dictionaries.
        rec_list = rec_list or []
        for idx, key in enumerate(sorted(d)):
            line = [
                "│" + " " * indent if i == 1 else " " * (indent + 1) for i in rec_list
            ]
            line.append("└──" if len(d) - 1 == idx else "├──")
            click.echo("".join(line), nl=False)
            if isinstance(d[key], dict):
                click.echo(key)
                new_rec_list = rec_list + [0 if len(d) - 1 == idx else 1]
                _tree_print(d[key], new_rec_list, verbose)
            else:
                leaf_txt = f"{key} -> {d[key]}" if verbose else key
                click.echo(leaf_txt)

    aliases = current_search.active_aliases if only_active else current_search.aliases
    active_aliases = current_search.active_aliases

    if only_aliases:
        click.echo(json.dumps(list(aliases.keys()), indent=4))
    else:
        # Mark active indices for printout
        aliases = {
            (k + (" *" if k in active_aliases else "")): v for k, v in aliases.items()
        }
        click.echo(_tree_print(aliases, verbose=verbose))


@index.command()
@click.argument("index_name")
@click.option("--force", is_flag=True, default=False)
@click.option("--verbose", is_flag=True, default=False)
@click.option(
    "--yes-i-know",
    is_flag=True,
    callback=abort_if_false,
    expose_value=False,
    prompt="Do you know that you are going to delete the index?",
)
@with_appcontext
@search_version_check
def delete(index_name, force, verbose):
    """Delete index by its name."""
    result = current_search_client.indices.delete(
        index=index_name,
        ignore=[400, 404] if force else None,
    )
    if verbose:
        click.echo(json.dumps(result))


@index.command()
@click.argument("index_name")
@click.option("-i", "--identifier", default=None)
@click.option("-b", "--body", type=click.File("r"), default=sys.stdin)
@click.option("--force", is_flag=True, default=False)
@click.option("--verbose", is_flag=True, default=False)
@with_appcontext
@search_version_check
def put(index_name, identifier, body, force, verbose):
    """Index input data."""
    result = current_search_client.index(
        index=index_name,
        id=identifier,
        body=json.load(body),
        op_type="index" if force or identifier is None else "create",
    )

    if verbose:
        click.echo(json.dumps(result))
