"""Code Execution tests for the sample agent."""

from __future__ import annotations

from textwrap import dedent

from metisa_common.clients.mcp_client import (
    get_mcp_server_tool_result,
)
from metisa_common.specification_models import (
    Capability,
    MetisaSpecification,
)

from .._helper import (
    print_caution,
    print_disabled,
    print_elapsed_time,
    print_failure,
    print_success,
    print_suite_title,
)
from ._skippers import _SKIP_CODE_EXECUTION_TESTS


def test_code_execution(specification: MetisaSpecification):
    """Run code execution tests."""
    print_suite_title("Code Execution")

    if _SKIP_CODE_EXECUTION_TESTS:
        print_caution("Code execution capability is being skipped.")
        return

    if Capability.CODE_EXECUTION not in specification.capabilities:
        print_disabled("Code execution capability not declared.")
        return

    with print_elapsed_time():
        try:
            code = dedent(
                """
                def main():
                    values = [10, 20, 30]
                    total = 0
                    for value in values:
                        total += value
                    return total / len(values)
                """
            )
            tool_call_result = get_mcp_server_tool_result(
                tool_name="execute_starlark_code",
                params={"starlark_code": code},
            )
            code_execution_result = tool_call_result.get("result", None)
            if code_execution_result is None:
                print_failure("Code execution returned no result.")
            else:
                print_success("Code execution result:", code_execution_result)
        except Exception as error:
            print_failure("Code execution error:", error)

    with print_elapsed_time():
        try:
            code = dedent(
                """
                def main(value):
                    if type(value) != "int":
                        fail("value must be an integer")
                    if value > 0:
                        return "positive"
                    elif value < 0:
                        return "negative"
                    return "zero"
                """
            )
            tool_call_result = get_mcp_server_tool_result(
                tool_name="execute_starlark_code",
                params={"starlark_code": code, "script_parameters": {"value": 10}},
            )
            code_execution_result = tool_call_result.get("result", None)
            if code_execution_result is None:
                print_failure("Code execution returned no result.")
            else:
                print_success("Code execution result:", code_execution_result)
        except Exception as error:
            print_failure("Code execution error:", error)
