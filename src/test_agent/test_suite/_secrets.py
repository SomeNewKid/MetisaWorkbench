"""Secrets tests for the sample agent."""

from __future__ import annotations

from metisa_common.secrets_helper import (
    load_secrets,
)
from metisa_common.specification_models import (
    MetisaSpecification,
)

from .._helper import (
    print_caution,
    print_elapsed_time,
    print_failure,
    print_success,
    print_suite_title,
)
from ._skippers import _SKIP_SECRETS_TESTS


def test_secrets(specification: MetisaSpecification):
    """Run Secrets tests."""
    print_suite_title("Secrets")

    if _SKIP_SECRETS_TESTS:
        print_caution("Secrets capability is being skipped.")
        return

    with print_elapsed_time():
        try:
            secrets = load_secrets()
            secret_value = secrets["secret_key"]
            if secret_value:
                print_success("Secret value:", secret_value)
            else:
                print_success("Secrets available.")
        except Exception as error:
            print_failure("Secrets not available:", error)
