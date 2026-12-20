"""Stand-in for the GitHub CLI used by end-to-end tests.

Behaviour is read from the JSON state file named by FAKE_GH_STATE, and every
invocation is appended to that file so tests can assert on the calls made.
"""

import json
import os
import sys


def main(args: list[str]) -> int:
    state_path = os.environ["FAKE_GH_STATE"]

    with open(state_path, encoding="utf-8") as file:
        state = json.load(file)

    state["calls"].append(args)

    if args[:2] == ["pr", "create"] and "--body-file" in args:
        if args[args.index("--body-file") + 1] == "-":
            state["bodies"].append(sys.stdin.read())

    # A comment body read from stdin (-F body=@-); used just below.
    if args[0] == "api" and "body=@-" in args:
        state["bodies"].append(sys.stdin.read())

    with open(state_path, "w", encoding="utf-8") as file:
        json.dump(state, file)

    if args == ["--version"]:
        print("gh version 2.0.0 (fake)")
        return 0

    if args[:2] == ["auth", "status"]:
        return 0 if state["authenticated"] else 1

    if args[:2] == ["pr", "list"]:
        if not state["authenticated"]:
            print("To get started with GitHub CLI, please run:  gh auth login", file=sys.stderr)
            return 4

        if state["pr_list_error"]:
            print(state["pr_list_error"], file=sys.stderr)
            return 1

        head = args[args.index("--head") + 1]
        base = args[args.index("--base") + 1]
        matches = [
            {"number": number, "url": pr["url"]}
            for number, pr in enumerate(state["open_prs"], start=1)
            if pr["head"] == head and pr["base"] == base
        ]
        print(json.dumps(matches[:1]))
        return 0

    if args[0] == "api":
        if state["api_error"]:
            print(state["api_error"], file=sys.stderr)
            return 1

        method = args[args.index("--method") + 1] if "--method" in args else "GET"
        path = next(arg for arg in args[1:] if arg.startswith("repos/"))

        if method == "GET":
            # --paginate --slurp: every page, as a list of pages.
            print(json.dumps([state["comments"]]))
        elif method == "POST":
            comment_id = 100 + len(state["comments"])
            state["comments"].append({"id": comment_id, "body": state["bodies"].pop()})
        elif method == "PATCH":
            comment_id = int(path.rsplit("/", 1)[-1])
            body = state["bodies"].pop()
            for comment in state["comments"]:
                if comment["id"] == comment_id:
                    comment["body"] = body

        with open(state_path, "w", encoding="utf-8") as file:
            json.dump(state, file)
        return 0

    if args[:2] == ["run", "list"]:
        if state["run_list_error"]:
            print(state["run_list_error"], file=sys.stderr)
            return 1

        commit = args[args.index("--commit") + 1]
        state_runs = [run for run in state["runs"] if run.get("headSha", commit) == commit]
        print(json.dumps([{k: v for k, v in run.items() if k != "headSha"} for run in state_runs]))
        return 0

    if args[:2] == ["pr", "create"]:
        if state["pr_create_error"]:
            print(state["pr_create_error"], file=sys.stderr)
            return 1

        print(state["pr_url"])
        return 0

    print(f"fake gh: unsupported command {args}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
