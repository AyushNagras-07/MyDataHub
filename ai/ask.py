"""CLI entry point for grounded natural-language queries on MyDataHub Gold data."""

import argparse
from pathlib import Path
import sys

from dotenv import load_dotenv

from ai.analytics_service import answer_question


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Ask natural-language analytics questions over MyDataHub Gold Delta tables."
    )
    parser.add_argument(
        "question",
        nargs="+",
        help="Natural-language question about your MyDataHub metrics.",
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    load_dotenv(dotenv_path=repo_root / ".env")

    question = " ".join(args.question).strip()
    response = answer_question(question)

    print("\n=== MyDataHub AI Insight ===")
    print(response.answer)
    print("\n--- Traceability ---")
    print(f"Provider: {response.llm_provider} (fallback={response.fallback_used})")
    print(f"Source:   {response.source_tool}")
    print(f"Rows:     {response.row_count}")
    print(f"SQL:      {response.executed_sql}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
