#!/usr/bin/env python3
"""CLI for the HR/IT helpdesk agent.

  python -m helpdesk.cli --question "How many annual leave days do I get?"
  python -m helpdesk.cli --json --question "How many leave days does E102 have left?"
  python -m helpdesk.cli --voice          # speak/listen loop (Windows SAPI)
  python -m helpdesk.cli                 # interactive text chat
"""
from __future__ import annotations

import argparse
import json
import sys

from .agent import answer_question
from .config import offline_mode


def print_result(result: dict) -> None:
    print("\nQuestion:", result["question"])
    print("Answer:", result["answer"])
    if result.get("sources"):
        print("Sources:", ", ".join(result["sources"]))
    flags = []
    if result.get("route"):
        flags.append(f"route={result['route']}")
    if result.get("blocked"):
        flags.append("blocked=prompt-injection")
    if result.get("reason") and not result.get("blocked"):
        flags.append(f"reason={result['reason']}")
    if flags:
        print("[" + " | ".join(flags) + "]")


def voice_loop() -> int:
    from .voice import listen, speak

    print("Voice mode (say 'quit' or press Ctrl+C to exit).")
    while True:
        try:
            print("\nListening (speak after the beep)...")
            question = listen()
            if not question:
                question = input("Couldn't hear you — type the question (Enter to retry): ").strip()
            if not question:
                continue
            if question.lower() in ("quit", "exit", "stop"):
                break
            result = answer_question(question)
            print_result(result)
            speak(result["answer"])
        except (KeyboardInterrupt, EOFError):
            break
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="HR/IT helpdesk agent (LangGraph + RAG + MCP)")
    parser.add_argument("--question", "-q", default="", help="ask one question and exit")
    parser.add_argument("--json", action="store_true", help="print JSON result")
    parser.add_argument("--voice", action="store_true", help="voice input/output loop")
    args = parser.parse_args()

    if args.voice:
        return voice_loop()

    if args.question:
        result = answer_question(args.question)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print_result(result)
        return 0

    mode = "offline extractive" if offline_mode() else "LLM"
    print(f"HR/IT Helpdesk Agent ({mode} mode). Type a question, or 'quit'.")
    while True:
        try:
            q = input("\nQuestion: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q:
            continue
        if q.lower() in ("quit", "exit"):
            break
        result = answer_question(q)
        print_result(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
