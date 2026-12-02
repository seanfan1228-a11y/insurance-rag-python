"""Export the engine as a standalone file for GitHub Pages and Pyodide."""

import argparse
from pathlib import Path


SOURCE = Path(__file__).with_name("engine.py")
BROWSER_ENGINE = SOURCE.parent.parent / "docs" / "policy_engine.py"
HEADER = "# Generated from insurance_rag/engine.py by python -m insurance_rag.export_browser.\n"


def browser_source():
    return (HEADER + SOURCE.read_text(encoding="utf-8")).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check the current export for drift.")
    args = parser.parse_args()
    content = browser_source()
    if args.check:
        if not BROWSER_ENGINE.exists() or BROWSER_ENGINE.read_bytes() != content:
            parser.exit(1, "Browser export is out of date. Run python -m insurance_rag.export_browser.\n")
    else:
        BROWSER_ENGINE.write_bytes(content)


if __name__ == "__main__":
    main()
