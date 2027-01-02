"""Offline smoke test. No server, chat, secrets, credentials, camera or microphone."""
import argparse
import json
import os
import sys

from . import catalog, local, lookup, policy, server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=os.getenv("JARVIS_AI_ARCHIVE_ROOT"))
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--find", help="Search names or use an Uzbek alias without inference")
    choice.add_argument("--cpu-once", choices=sorted(policy.CPU),
                        help="Run the selected CPU model once on one line from stdin")
    options = parser.parse_args()
    if not options.root:
        parser.error("Set JARVIS_AI_ARCHIVE_ROOT or pass --root")
    try:
        data = catalog.load(options.root)
        if options.find is not None:
            group, _ = lookup.route(options.find)
            rows = lookup.search(data, options.find) if options.find.strip() else []
            result = {"snapshot": data.snapshot, "tab": group,
                      "status": ("NO_RESULT" if not rows else "CATALOG_ONLY_OR_SERVER_OPT_IN"
                                 if group == "models" else "CATALOG_ONLY"),
                      "matches": [{"name": s.name, "present": s.present} for s in rows[:12]]}
        elif options.cpu_once:
            prompt = sys.stdin.readline(514).rstrip("\r\n")
            result = local.run(data, options.cpu_once, prompt, approved=True)
        else:
            routes = []
            for item in data.models:
                if item.name in policy.CPU:
                    try:
                        policy.check_cpu(item)
                        status = "CPU preflight passed, digests checked on use"
                    except catalog.Blocked as exc:
                        status = str(exc)
                elif server.eligible(item):
                    status = "server opt-in only"
                else:
                    status = "catalog only"
                routes.append({"id": item.name, "present": item.present, "route": status})
            result = {"snapshot": data.snapshot, "counts": data.summary(),
                      "warnings": data.warnings, "models_and_datasets": routes}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except catalog.Blocked as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
