"""Retrieval accuracy check against a real indexed repo (default: pallets/flask).

Runs a fixed question set twice - vector-only and hybrid - and reports hit@k: whether a
chunk from the expected file appears in the top k. Also prints the honesty-gate signals
for a few off-topic questions so the thresholds stay calibrated.

    python -m scripts.eval_retrieval            # uses REPOGUIDE_* env, repo from EVAL_REPO
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.config import Settings
from app.services.index_service import IndexService
from app.services.parser_service import ParserService

REPO = os.environ.get("EVAL_REPO", "pallets/flask")
TOP_K = 5

# question -> acceptable path substrings; any of them in the top hits counts as a hit
QA_SET = [
    ("How are URLs routed to view functions?", ["src/flask/views.py", "src/flask/sansio/app.py", "src/flask/app.py"]),
    ("How do I render a template?", ["src/flask/templating.py"]),
    ("What does the before_request decorator do?", ["scaffold.py"]),
    ("How are blueprints registered?", ["blueprints.py"]),
    ("How do sessions work?", ["src/flask/sessions.py"]),
    ("How do I register an error handler?", ["scaffold.py", "sansio/app.py"]),
    ("What is the application context?", ["src/flask/ctx.py"]),
    ("How does jsonify work?", ["src/flask/json", "src/flask/sansio"]),
    ("How do I run the dev server from the command line?", ["src/flask/cli.py"]),
    ("How does the test client work?", ["src/flask/testing.py"]),
]

OFF_TOPIC = [
    "How do I bake sourdough bread?",
    "Where is the Kubernetes autoscaler configured?",
    "What is the capital of France?",
]


def run(index: IndexService, hybrid: bool) -> tuple[int, list[tuple[str, bool, str]]]:
    index._s.search_hybrid = hybrid
    rows = []
    hits_n = 0
    for question, expected in QA_SET:
        hits = index.search(REPO, question, TOP_K)
        hit = next((h for h in hits if any(exp in h.path for exp in expected)), None)
        hits_n += bool(hit)
        rows.append((question, bool(hit), f"{hit.path}:{hit.start_line} [{hit.origin}]" if hit else "-"))
    return hits_n, rows


def main() -> None:
    settings = Settings()
    index = IndexService(settings, ParserService(settings))
    if index.get_status(REPO) is None:
        sys.exit(f"{REPO} is not indexed - clone and index it first")

    vec_n, vec_rows = run(index, hybrid=False)
    hyb_n, hyb_rows = run(index, hybrid=True)

    print(f"repo: {REPO}   top-{TOP_K}   questions: {len(QA_SET)}\n")
    print(f"{'question':52} {'vector':6} {'hybrid':6}  hybrid top hit")
    for (q, ok_v, _), (_, ok_h, where) in zip(vec_rows, hyb_rows):
        print(f"{q[:52]:52} {'HIT' if ok_v else 'miss':6} {'HIT' if ok_h else 'miss':6}  {where}")
    print(f"\nhit@{TOP_K}:  vector-only {vec_n}/{len(QA_SET)}   hybrid {hyb_n}/{len(QA_SET)}")

    print("\nhonesty-gate signals (off-topic questions should stay below the bars):")
    for question in OFF_TOPIC:
        _hits, diag = index.search_scored(REPO, question, TOP_K)
        print(f"  {question[:50]:50}  max_vector={diag['max_vector']:.3f}  max_keyword={diag['max_keyword']:.2f}")
    covered_bar = (index._s.answer_min_vector, index._s.answer_min_keyword)
    print(f"  bars: answer_min_vector={covered_bar[0]}  answer_min_keyword={covered_bar[1]}")


if __name__ == "__main__":
    main()
