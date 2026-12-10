"""editguard: check that an edit to a web page changed only what it was meant to."""
from .edit import Edit, apply_to_html
from .gate import Finding, check_edit
from .checks import Issue, page_issues
from .page import parse

__all__ = ["Edit", "apply_to_html", "Finding", "check_edit", "Issue", "page_issues", "parse"]
