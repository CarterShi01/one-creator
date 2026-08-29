"""Worker entrypoint used by the Gate-3 production-flow integration check."""
import os

from hands.runner.oc_runner.prefect_flow import card_flow


def main():
    card_flow.serve(name="oc-0119-gate3-main", pause_on_shutdown=False,
                    print_starting_message=False)


if __name__ == "__main__":
    main()

