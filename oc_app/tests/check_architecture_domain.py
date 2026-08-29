"""Architecture/Brain stays absent until its abstraction is redesigned."""

from contexture.server.application import compile_application

from oc_app.bootstrap.application import app


def check() -> None:
    compiled = compile_application(app)
    refs = {ref for ref, _node in compiled.index.walk()}
    assert "architecture" not in refs
    assert "architecture/brain" not in refs
    assert "architecture/search" not in refs
    assert "architecture/inspect" not in refs
    assert "brain" not in {prompt.name for prompt in app.prompts}


def main() -> int:
    check()
    print("oc_app Architecture/Brain suspension: no active Role, Tool, or Prompt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
