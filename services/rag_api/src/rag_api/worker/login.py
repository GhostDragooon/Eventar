"""Staff sign-in for the command line tools (card B9-F4-B). Run from services/rag_api/:

    PYTHONPATH=src uv run python -m rag_api.worker.login login --email you@example.org
    PYTHONPATH=src uv run python -m rag_api.worker.login logout

`login` emails you a sign-in link. Do not click it: copy its address and paste it when asked. The session is saved in a file only
you can read (default ~/.config/eventar/staff-session.json, or EVENTAR_STAFF_SESSION_FILE) and renews itself. The forms commands
use it when RAG_STAFF_JWT is not set. Needs SUPABASE_URL and SUPABASE_ANON_KEY (README, Run). Never prints a token or the link.

Exit 0 ok; 1 invalid input; 2 not authorised or link refused; 3 too many requests; 4 sign-in service unavailable.
"""

import argparse
import getpass
import re
import sys

from rag_api.worker.forms import Exit, Parser

ROLE = "eventar_staff"


def cmd_login(args, staff_session) -> None:
    from rag_api.auth import membership, tokens

    if not re.fullmatch(r"[^@\s]+@[^@\s]+", args.email):
        raise Exit(1, "--email must be one email address")
    staff_session.request_link(args.email)
    print("If this address has an account, an email with a sign-in link is on its way (check spam; no email after a few minutes: "
          "press Ctrl-C and check the address). Do NOT click the link: copy its address and paste it here. The pasted text is not shown.",
          file=sys.stderr)
    try:
        link = getpass.getpass("Link address: ")
    except EOFError:
        raise Exit(1, "no link was pasted") from None
    session = staff_session.redeem(link)
    try:
        staff = membership.resolve_staff(session["access_token"], tokens.verify_token(session["access_token"]))
        allowed = staff.role == ROLE
    except membership.NotAuthorised:
        allowed = False
    except (membership.AuthUnavailable, staff_session.SessionError):
        staff_session.end_server_session(session["access_token"])
        raise Exit(4, "cannot check staff membership: ask a developer to check the local stack (supabase status)") from None
    if not allowed:
        staff_session.end_server_session(session["access_token"])
        raise Exit(2, f"not authorised: the account for this address is not an active {ROLE} member (a different role, or the wrong address). "
                         "Nothing was saved. Check the address you typed, then ask an admin.")
    try:
        staff_session.save(session)
    except staff_session.SessionError:
        staff_session.end_server_session(session["access_token"])
        raise
    print(f"Signed in. The session is saved in {staff_session.path()} and renews itself while you use it.")


def cmd_logout(args, staff_session) -> None:
    existed, ended = staff_session.logout()
    if not existed:
        print("No saved sign-in.")
    elif ended:
        print("Signed out.")
    else:
        print("Signed out on this computer. The service could not be told (it was down or the sign-in had already ended); "
              "a sign-in that is still alive ends by itself later.")


def build_parser() -> Parser:
    parser = Parser(prog="rag_api.worker.login", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser, metavar="command")
    p = sub.add_parser("login", help="email a sign-in link, then save the session")
    p.add_argument("--email", required=True)
    p.set_defaults(func=cmd_login)
    p = sub.add_parser("logout", help="end the saved session and delete the file")
    p.set_defaults(func=cmd_logout)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        try:
            from rag_api.auth import staff_session
        except RuntimeError as error:  # settings names the missing variable
            raise Exit(1, str(error)) from None
        try:
            args.func(args, staff_session)
        except staff_session.SessionError as error:
            raise Exit(error.code, str(error)) from None
    except KeyboardInterrupt:
        print("\nCancelled. Nothing was saved.", file=sys.stderr)
        return 1
    except Exit as stop:
        if stop.message:
            print(stop.message, file=sys.stderr)
        return stop.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
