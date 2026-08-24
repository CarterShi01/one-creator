"""Register and serve the isolated durable probe deployment."""

from .flow import durable_probe


def main() -> None:
    durable_probe.serve(
        name="oc-0119-poc",
        pause_on_shutdown=False,
        print_starting_message=False,
    )


if __name__ == "__main__":
    main()
