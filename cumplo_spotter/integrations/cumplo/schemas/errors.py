"""Helper to report validation errors."""

from pydantic import ValidationError


def describe_errors(error: ValidationError) -> str:
    """
    Summarize a validation error.

    The values are left out because they include personal data.

    """
    return ", ".join(
        f"{'.'.join(map(str, problem['loc']))} {problem['type']}" for problem in error.errors(include_input=False)
    )
