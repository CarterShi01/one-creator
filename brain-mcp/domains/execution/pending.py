"""brain-mcp - domains/execution/pending: the single format and single
state machine for a human-in-the-loop item, shaped after ACP.

## Why this module has to exist

A founding invariant, stated plainly: there is exactly one source of
truth — a Backlog card in a storage work unit — and exactly two
interaction trigger points: whichever hand is running, and the cockpit.
And the cockpit's own capability must be independent of which hand is
executing — whatever's possible on the cockpit for a card must be
identical whether that card is being run by one provider, an interactive
coding agent, or another.

Before this module existed, that wasn't true: the format — a request
marker — lived inside a runner's own private module, absent from the
cockpit entirely; the pending-to-resolved state transition had no
implementation at all, existing only as prose inside a prompt. A state
machine written into a prompt gets skipped; one written into code
cannot be.

## Why the shape is copied directly from ACP rather than invented here

The founder's own framing: lean toward the ACP protocol, since a future
runner will need the same thing — using a more standard, industry-wide
protocol narrows the room for reinventing something that already exists.

But ACP only covers half the problem, and that half needs to be stated
precisely:

| layer | who's responsible | why |
|---|---|---|
| talking to the executing agent | ACP itself (its permission-request RPC, options, and outcome) | an off-the-shelf standard, zero invention needed |
| talking to a person (a persistent pending item) | this module plus a Backlog card comment | ACP is connection-scoped — a request lives and dies with the connection. Our hard requirement is that a person may answer from a different surface after the live run that asked has already died — something ACP structurally cannot provide, and shouldn't try to |

So this module is a persistent projection of an ACP permission request.
Its fields borrow ACP's own vocabulary directly: an options list, each
with an option id, name, and kind drawn from the same four-value
enum (allow-once, allow-always, reject-once, reject-always); an answer
is simply an option id sent back.

Three benefits from this: first, any future ACP-speaking executor plugs
in with zero translation, since its own permission-request parameters
are already this module's payload; second, the cockpit only ever
renders one shape of options, with no need to know which executor is
behind it; third, an external gateway's own once/session/deny choices
collapse into a single translation performed only at that boundary, and
never leak into this module's internal vocabulary.

## One deliberate split between format and policy

ACP has an allow-always option, while an external gateway's own approval
call deliberately refuses to accept "always" — it would write a
permanent, cross-session allowlist entry, permanently loosening
restrictions on a shell-capable agent from a single click.

The resolution: the format keeps allow-always, staying faithful to ACP;
policy, by default, simply never offers that option, and the
translation layer explicitly rejects it if somehow received. Format
fidelity and policy tightening are two separate concerns — loosening
this later is a policy change, never a format change.

## Two kinds of pending item, the minimum addition beyond ACP

ACP has no separate "clarify" RPC — an agent asking a question simply
ends its turn and waits for the next prompt. So this only distinguishes
two kinds:

| kind | ACP equivalent | what a person provides |
|---|---|---|
| permission | the permission-request RPC | picks one option id |
| input | a turn ending and awaiting user input (including a hand-side "I'm stuck") | free text |

## Format, stored in the card's own comment — an existing Backlog persistence mechanism

A request marker followed by a JSON block (see the request-keys set
below), and a resolved marker followed by a JSON block carrying the
request id, chosen option, free text, who answered, and when.

pending means: a request marker appeared, and no resolved marker with
the same request id followed it. That single rule is all it takes for
both surfaces reading the same comment to arrive at the identical
answer — drift between them is structurally impossible.

"""
import json
import re

MARKER_REQUEST = "OC_HITL_REQUEST"
MARKER_RESOLVED = "OC_HITL_RESOLVED"

# ACP's full PermissionOptionKind set, copied exactly — adding to it
# would stop being ACP; removing from it would silently drop an option
# once a real ACP-speaking executor is connected in the future
OPTION_KINDS = ("allow_once", "allow_always", "reject_once", "reject_always")

# the policy layer: kinds never offered to a person by default, per
# the module docstring's format-versus-policy split
POLICY_WITHHELD_KINDS = ("allow_always",)

KINDS = ("permission", "input")

# an outbound constructive allowlist: however the underlying
# representation changes, the shape going out stays fixed
REQUEST_KEYS = ("request_id", "source", "kind", "question", "options",
                "tool_call", "card", "board", "run_id", "resume")

_FENCE = re.compile(r"```json\s*(\{.*?\})\s*```", re.S)

# ACP kind to an external gateway's own choice value — the single
# translation point, used only at the relay boundary
_GATEWAY_CHOICE = {"allow_once": "once", "reject_once": "deny", "reject_always": "deny"}


def to_gateway_choice(kind):
    """Translates an ACP option kind into an external gateway's own approval
    choice.

    allow_always returns None, meaning translation is refused: the
    gateway deliberately doesn't accept an always value, and silently
    downgrading it to once here would let a person believe they'd
    granted permanent allowance when only a single run was actually
    permitted — a distortion worse than simply raising an error.
    """
    return _GATEWAY_CHOICE.get(str(kind or ""))


def default_options():
    """The default closed set of options used for a permission request that
provided none, already filtered by policy to exclude allow_always."""
    return [
        {"optionId": "allow_once", "name": "批准这一次", "kind": "allow_once"},
        {"optionId": "reject_once", "name": "这次拒绝", "kind": "reject_once"},
        {"optionId": "reject_always", "name": "拒绝并别再问", "kind": "reject_always"},
    ]


def _clean_options(kind, options):
    if kind != "permission":
        return []
    out, seen = [], set()
    for raw in options or []:
        if not isinstance(raw, dict):
            continue
        opt_kind = str(raw.get("kind") or "")
        opt_id = str(raw.get("optionId") or raw.get("option_id") or opt_kind)
        if opt_kind not in OPTION_KINDS or not opt_id or opt_id in seen:
            continue
        if opt_kind in POLICY_WITHHELD_KINDS:
            continue                       # blocked at the policy
            # layer, never at the format layer, per the module docstring
        seen.add(opt_id)
        out.append({"optionId": opt_id,
                    "name": str(raw.get("name") or opt_id)[:64],
                    "kind": opt_kind})
    return out[:8] or default_options()


def build_request(*, request_id, card, board, run_id=None, kind="input",
                  question="", options=None, tool_call=None,
                  source="hand", resume=None):
    """Constructs one pending item. The single construction entry point —
nothing is allowed to assemble this dict by hand elsewhere."""
    kind = kind if kind in KINDS else "input"
    return {
        "request_id": str(request_id or "")[:128],
        "source": str(source or "hand")[:32],
        "kind": kind,
        "question": str(question or "")[:2000],
        "options": _clean_options(kind, options),
        # an ACP tool-call summary — title, kind, locations. Never
        # interpreted, carried through unchanged — the cockpit uses it
        # to render "what it wants to do," and that's exactly what a
        # person's decision is based on
        "tool_call": tool_call if isinstance(tool_call, dict) else {},
        "card": str(card or ""),
        "board": str(board or ""),
        "run_id": run_id,
        # opaque resumption information, things like a gateway run id or
        # request id from ACP. This module never interprets it — stored
        # and returned unchanged, so adding a new executor never requires
        # a format change
        "resume": resume if isinstance(resume, dict) else {},
    }


def _payload(body):
    """Extracts JSON out of a comment's body. Returns None when it can't be
extracted — never guesses, never returns a partial result."""
    match = _FENCE.search(str(body or ""))
    if not match:
        return None
    try:
        got = json.loads(match.group(1))
    except (ValueError, TypeError):
        return None
    return got if isinstance(got, dict) else None


def request_body(request):
    """A request's comment body. The format has exactly one place that
produces it."""
    picked = {k: request.get(k) for k in REQUEST_KEYS}
    return (MARKER_REQUEST + "\n```json\n"
            + json.dumps(picked, ensure_ascii=False, sort_keys=True, indent=2)
            + "\n```\n人可在 `/next` 或 oc-cockpit 任一处回答 —— 两处等价。")


def resolved_body(resolution):
    return (MARKER_RESOLVED + "\n```json\n"
            + json.dumps(resolution, ensure_ascii=False, sort_keys=True, indent=2)
            + "\n```")


def parse(comments):
    """Converts a card's comments into pending items and resolved ids. The
    state machine has exactly one implementation, here.

    The rule in one sentence: a request marker appeared with no resolved
    marker carrying the same request id — that's pending.

    The same request id projected multiple times, e.g. a runner
    resending after a restart, counts as one entry, using the earliest
    timestamp among the duplicates — what a person cares about is how
    long this has been waiting, not how many times the system resent it.
    """
    requests, resolved = {}, set()
    for row in comments or []:
        body = str(row.get("body") or "")
        if MARKER_RESOLVED in body:
            got = _payload(body)
            if got and got.get("request_id"):
                resolved.add(str(got["request_id"]))
            continue
        if MARKER_REQUEST not in body:
            continue
        got = _payload(body)
        if not got or not got.get("request_id"):
            continue                       # a malformed shape is
            # treated as absent, never rendered half-formed
        rid = str(got["request_id"])
        if rid in requests:
            continue                       # an earlier entry already
            # exists; a resend never overwrites it
        item = {k: got.get(k) for k in REQUEST_KEYS}
        item["request_id"] = rid
        item["asked_at"] = row.get("created_at")
        item["comment_id"] = row.get("id")
        requests[rid] = item
    pending = [v for k, v in requests.items() if k not in resolved]
    pending.sort(key=lambda x: (str(x.get("asked_at") or ""), x.get("request_id")))
    return pending, resolved


def pick_option(request, option_id):
    """Looks up an option in a request by its option id. Returns None when
    not found — never guesses.

    Deliberately has no fallback: a guessed option could mean approving
    a shell-capable agent to install something — the cost of guessing
    wrong is far greater than simply asking a person to answer again.
    """
    for opt in request.get("options") or []:
        if str(opt.get("optionId")) == str(option_id):
            return opt
    return None


def validate_answer(request, option_id=None, text=None):
    """Validates an answer's legitimacy. Returns None when valid, otherwise
a readable error string."""
    if request.get("kind") == "permission":
        if not option_id:
            return "permission 待人项要选一个 optionId:%s" % (
                "/".join(o.get("optionId", "") for o in request.get("options") or []))
        if pick_option(request, option_id) is None:
            return "optionId %r 不在这条请求给出的选项里:%s" % (
                option_id, [o.get("optionId") for o in request.get("options") or []])
        return None
    if not str(text or "").strip():
        return "input 待人项要给 text(你的答复/说明)。"
    return None


__all__ = ["MARKER_REQUEST", "MARKER_RESOLVED", "OPTION_KINDS", "KINDS", "REQUEST_KEYS",
           "POLICY_WITHHELD_KINDS", "default_options", "build_request", "request_body",
           "resolved_body", "parse", "pick_option", "validate_answer", "to_gateway_choice"]
