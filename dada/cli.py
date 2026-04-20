import argparse
import sys


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dada",
        description="DADA — NotebookLM automation CLI",
    )
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    sub.add_parser("login", help="Authenticate with NotebookLM via Google sign-in")

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "login":
        from dada.login import login
        login()
    else:
        parser.print_help()
        sys.exit(1)
