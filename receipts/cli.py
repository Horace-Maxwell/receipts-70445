"""receipts: one command for the whole project.

  receipts weekly --monday 2026-11-23        build the watchlist briefs for a week
  receipts eval --runs 3 --tag midpoint      run / re-score the locked test cases
  receipts brief NVDA [--week 2026-11-16]    print a stored brief (or --generate one with a model key)
  receipts documents TSLA --week 2026-11-23  collect and print one company-week of documents as JSON
  receipts check NVDA 2026-11-16 brief.json  run the source check on a brief file
  receipts serve [--port 8000]               REST API + MCP endpoint (/mcp) + pages
  receipts mcp                               MCP server over stdio (Claude Desktop, local clients)
"""
import argparse
import json
import logging
import sys


def _print(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="receipts", description="Weekly, sourced stock briefs.")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("weekly", help="build the watchlist briefs for one Monday", add_help=False)
    sub.add_parser("eval", help="run or re-score the test cases", add_help=False)
    b = sub.add_parser("brief", help="print a brief")
    b.add_argument("ticker"); b.add_argument("--week"); b.add_argument("--generate", action="store_true")
    b.add_argument("--json", action="store_true")
    d = sub.add_parser("documents", help="collect one company-week of documents")
    d.add_argument("ticker"); d.add_argument("--week")
    c = sub.add_parser("check", help="run the source check on a brief JSON file")
    c.add_argument("ticker"); c.add_argument("week"); c.add_argument("file")
    s = sub.add_parser("serve", help="run the HTTP server (REST + MCP)")
    s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8000)
    sub.add_parser("mcp", help="run the MCP server over stdio")

    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("weekly", "eval"):  # pass the rest straight to those modules' own parsers
        if argv[0] == "weekly":
            from .weekly import main as weekly_main
            return weekly_main(argv[1:])
        from .config import ROOT
        sys.path.insert(0, str(ROOT))  # eval/ lives in the repo, next to the package
        sys.argv = ["eval.run"] + argv[1:]
        from eval.run import main as eval_main
        return eval_main()
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    from . import service
    try:
        if a.cmd == "brief":
            v = service.generate_brief(a.ticker, a.week) if a.generate else service.get_brief(a.ticker, a.week)
            _print(v) if a.json else print(service.to_text(v))
        elif a.cmd == "documents":
            _print(service.get_week_documents(a.ticker, a.week))
        elif a.cmd == "check":
            with open(a.file) as f:
                v = service.check_brief(a.ticker, a.week, json.load(f))
            print(service.to_text(v))
            return 0 if v["check"]["passed"] else 2
        elif a.cmd == "serve":
            import uvicorn
            uvicorn.run("receipts.server.api:app", host=a.host, port=a.port, proxy_headers=True,
                        forwarded_allow_ips="*")
        elif a.cmd == "mcp":
            from .server.mcp_app import main as mcp_main
            mcp_main()
    except service.ServiceError as e:
        print(f"error: {e.message}" + (f"\nhint: {e.hint}" if e.hint else ""), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
