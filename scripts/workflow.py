"""Compatibility entry point for python -m scripts.workflow."""
import sys

from survey_tools import workflow

if __name__ == "__main__":
    raise SystemExit(workflow.main())

# Keep the original import path and the packaged engine on one module instance.
sys.modules[__name__] = workflow
