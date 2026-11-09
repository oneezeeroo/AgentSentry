"""Operator-only command-line tools for the AgentSentry online pilot.

Examples:
  python -m app.study_admin init
  python -m app.study_admin issue human 3
  python -m app.study_admin issue scripted_bot 3
  python -m app.study_admin issue ai_agent 3

Requires DATABASE_URL. Never commit, paste publicly, or log issued codes.
"""
import argparse
import os
import secrets

from app.online_study import SCHEMA, connect, hash_code


def main():
    p = argparse.ArgumentParser(description="Manage AgentSentry pilot database and enrollment codes")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    issue = sub.add_parser("issue")
    issue.add_argument("condition", choices=("human", "scripted_bot", "ai_agent"))
    issue.add_argument("count", type=int)
    args = p.parse_args()
    if not os.environ.get("DATABASE_URL"):
        p.error("DATABASE_URL must be configured securely")
    if args.command == "init":
        with connect() as db:
            db.execute(SCHEMA)
        print("Study database tables initialized.")
    elif args.command == "issue":
        if not 1 <= args.count <= 100:
            p.error("count must be between 1 and 100")
        codes = [secrets.token_urlsafe(24) for _ in range(args.count)]
        with connect() as db:
            for code in codes:
                db.execute("INSERT INTO study_codes(code_hash,condition) VALUES (%s,%s)",
                           (hash_code(code), args.condition))
        print("Give each one-time code privately to the corresponding authorized tester.")
        for code in codes:
            print(code)


if __name__ == "__main__":
    main()
