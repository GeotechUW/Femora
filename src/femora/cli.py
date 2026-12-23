"""Installed command entry point; feature modules own their command logic."""

import argparse
import sys


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "jobs":
        from .jobs.__main__ import main as jobs_main
        return jobs_main(argv[1:], prog="femora jobs")
    if argv and argv[0] == "examples":
        from .examples import main as examples_main
        return examples_main(argv[1:], prog="femora examples")
    parser = argparse.ArgumentParser(prog="femora")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("jobs", help="discover, track, and run workflows")
    commands.add_parser("examples", help="list, copy, and download Femora's examples")
    parser.parse_args(argv)
