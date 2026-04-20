#!/usr/bin/env python3
"""
Simple CLI wrapper for notebook-manager operations.
Usage: python -m notebooklm.cli <command> [args...]
"""

import json
import sys
from notebook_manager.manager import (
    run_create, run_list, run_add_source, run_generate, run_check
)


def main():
    args = sys.argv[1:]
    if not args:
        print("Commands: list | create <alias> <title> | add-source <alias> <type> <value> | generate <alias> <type> | check")
        sys.exit(1)

    cmd = args[0]

    match cmd:
        case "list":
            result = run_list()
        case "create":
            if len(args) < 3:
                print("Usage: create <alias> <title>")
                sys.exit(1)
            result = run_create(args[1], " ".join(args[2:]))
        case "add-source":
            if len(args) < 4:
                print("Usage: add-source <alias> <type> <value>  (type: web|youtube|pdf|text)")
                sys.exit(1)
            result = run_add_source(args[1], args[2], args[3])
        case "generate":
            if len(args) < 3:
                print("Usage: generate <alias> <type>  (type: flashcards|slides|infographic|audio|quiz)")
                sys.exit(1)
            result = run_generate(args[1], args[2])
        case "check":
            result = run_check()
        case _:
            print(f"Unknown command: {cmd}")
            sys.exit(1)

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
