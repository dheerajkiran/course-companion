import argparse
import json
import os
from dataclasses import asdict


def main():
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    parser = argparse.ArgumentParser(description="Course Companion — offline study assistant")
    parser.add_argument("--index", action="store_true", help="Index transcripts and exit")
    parser.add_argument("--rebuild", action="store_true", help="Force a full index rebuild")
    parser.add_argument("--search", help="Search transcripts without loading the chat model")
    parser.add_argument("--ask", help="Ask a question using direct local model inference")
    parser.add_argument("--section", type=int, choices=[1, 2, 3, 4])
    parser.add_argument("--screenshot", help=argparse.SUPPRESS)
    args = parser.parse_args()
    from .assistant import Companion

    companion = Companion()
    if args.index or args.rebuild:
        print(json.dumps(companion.library.index(print, force=args.rebuild), indent=2))
    elif args.search:
        print(json.dumps(companion.library.search(args.search, section=args.section), indent=2))
    elif args.ask:
        conversation = companion.store.new_conversation()
        result = companion.answer(
            conversation,
            args.ask,
            section=args.section,
            on_token=lambda t: print(t, end="", flush=True),
        )
        print("\n\n" + json.dumps(asdict(result), indent=2))
    else:
        from .desktop import run

        run(companion, screenshot=args.screenshot)


if __name__ == "__main__":
    main()
