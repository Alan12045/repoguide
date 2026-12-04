"""Application settings. Every tunable value is read from the environment (prefix REPOGUIDE_) or a .env file."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "RepoGuide API"
    app_description: str = (
        "Backend for the RepoGuide browser extension: indexes GitHub repos and answers questions about them."
    )
    version: str = "0.9.0"
    environment: str = "development"

    # Server
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "info"

    # HTTP surface
    api_prefix: str = ""
    docs_url: str = "/docs"

    # CORS: the extension calls from github.com pages and from its own chrome-extension:// origin.
    cors_allowed_origins: list[str] = ["https://github.com"]
    cors_allowed_origin_regex: str = r"chrome-extension://.*"
    cors_allowed_methods: list[str] = ["GET", "POST"]
    cors_allowed_headers: list[str] = ["*"]

    # Repository store and cloning. {repo} in the URL template expands to "owner/name".
    repo_store_dir: str = "data/repos"
    clone_url_template: str = "https://github.com/{repo}.git"
    clone_depth: int = 1
    clone_timeout_s: int = 300
    github_token: str | None = None  # optional; passed as a git extraheader, never in URLs or logs
    github_api_base: str = "https://api.github.com"  # metadata + search for the similar-repos feature
    similar_max_results: int = 8
    similar_timeout_s: float = 20.0
    # Ranking blend, per the product rule "similarity = how close the topic and project of
    # both repos are": topic overlap (Jaccard) + project-purpose similarity (local MiniLM
    # embedding of descriptions + topics), with a small same-language bonus.
    # Stars are only the tiebreak.
    similar_topic_weight: float = 0.45
    similar_semantic_weight: float = 0.45
    similar_language_weight: float = 0.10


    # Optional cross-encoder reranker (FlashRank, local ONNX, no key) over the top
    # hybrid candidates. Missing package/model degrades to plain hybrid retrieval.
    rerank_enabled: bool = True
    rerank_model: str = "ms-marco-MiniLM-L-12-v2"
    rerank_candidates: int = 20
    rerank_passage_chars: int = 1200
    # Final candidate score blends the reranker with the fused vector+BM25 rank (normalized),
    # so neither signal alone can tank a good chunk. 0.5-0.6 measured best on the eval set.
    rerank_blend_weight: float = 0.6

    # Parsing and indexing (tree-sitter + Chroma). Extension -> tree-sitter language name.
    chroma_dir: str = "data/chroma"
    index_extensions: dict[str, str] = {
        ".py": "python", ".js": "javascript", ".jsx": "javascript", ".ts": "typescript", ".tsx": "tsx",
        ".go": "go", ".rs": "rust", ".java": "java", ".rb": "ruby", ".c": "c", ".h": "c",
        ".cpp": "cpp", ".hpp": "cpp", ".cs": "c_sharp", ".php": "php",
    }
    # Symbol node types per tree-sitter language: these become searchable chunks.
    symbol_node_types: dict[str, list[str]] = {
        "python": ["function_definition", "class_definition"],
        "javascript": ["function_declaration", "class_declaration", "method_definition", "generator_function_declaration"],
        "typescript": ["function_declaration", "class_declaration", "method_definition", "generator_function_declaration"],
        "tsx": ["function_declaration", "class_declaration", "method_definition", "generator_function_declaration"],
        "go": ["function_declaration", "method_declaration", "type_declaration"],
        "rust": ["function_item", "struct_item", "impl_item"],
        "java": ["method_declaration", "class_declaration", "interface_declaration", "constructor_declaration"],
        "ruby": ["method", "singleton_method", "class"],
        "c": ["function_definition"],
        "cpp": ["function_definition", "class_specifier"],
        "c_sharp": ["method_declaration", "class_declaration", "constructor_declaration"],
        "php": ["function_definition", "method_declaration", "class_declaration"],
    }
    # Plain-text files are chunked by line windows instead of symbols.
    index_text_extensions: list[str] = [".md", ".rst", ".txt", ".toml", ".yaml", ".yml", ".cfg", ".ini"]
    index_skip_dirs: list[str] = [".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".tox", ".mypy_cache"]
    index_max_file_bytes: int = 200_000
    chunk_fallback_lines: int = 80
    max_chunk_chars: int = 4000
    search_default_k: int = 5
    # Hybrid retrieval: vector similarity fused with BM25 keyword ranking (reciprocal rank
    # fusion). Candidates are k * mult from each half before fusion.
    search_hybrid: bool = True
    search_candidate_mult: int = 6
    rrf_k: int = 60
    hybrid_vector_weight: float = 1.0
    hybrid_keyword_weight: float = 1.0
    # Diversity: cap chunks per file in the fused results so a cluster of near-identical
    # test or docs chunks cannot fill the whole top-k and hide the source file.
    search_max_per_file: int = 2
    # Honesty gate: below both bars the question is judged not covered by the repo, and /ask
    # declines instead of letting the LLM guess. Calibrated against the flask index.
    answer_min_vector: float = 0.30
    answer_min_keyword: float = 5.0

    # LLM provider. "gemini" uses the key below; "ollama" is the no-key local fallback;
    # "none" makes answer/summary endpoints report 503 until a provider is configured.
    llm_provider: str = "none"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_api_base: str = "https://generativelanguage.googleapis.com/v1beta"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"
    llm_timeout_s: int = 90
    llm_max_answer_tokens: int = 1024
    llm_max_summary_tokens: int = 2048
    answer_chunk_k: int = 8
    # Explain a file or folder: how many of its chunks reach the LLM, and the per-file cap
    # when a folder is explained (so one big file cannot crowd out its siblings).
    explain_max_chunks: int = 12
    explain_max_per_file: int = 4
    # Folder explains also list the folder's files and the files elsewhere that import it.
    explain_folder_list_files: int = 20
    explain_folder_max_references: int = 8
    # Purpose map: how many top-level folders get a one-line purpose, the chunk sample each
    # one contributes to the prompt, and how many file names are listed per folder.
    map_max_folders: int = 12
    map_sample_per_folder: int = 2
    map_folder_list_files: int = 8

    # Impact view: blast radius breadth-first walk caps, summary context.
    impact_blast_max: int = 200
    impact_blast_sample: int = 8
    impact_role_chunks: int = 3

    # Hardening: mutating-call rate limit per client (0 disables), LLM transient retries.
    rate_limit_requests: int = 30
    rate_limit_window_s: int = 60
    llm_max_retries: int = 1
    llm_retry_backoff_s: float = 2.0

    # Answer feedback: JSONL store for thumbs up/down ratings, input truncation
    feedback_path: str = "data/feedback.jsonl"
    feedback_max_question_chars: int = 500
    feedback_max_answer_chars: int = 1000

    # Commit story: 0 = full history (git fetch --unshallow), otherwise --deepen=N.
    story_fetch_depth: int = 0
    story_max_commits: int = 20000
    story_chapter_gap_days: int = 150
    story_release_pattern: str = r"(?i)\b(release|version)\b.*\d+\.\d+"
    story_max_chapters: int = 8
    story_chapter_sample: int = 10
    summary_readme_chars: int = 6000
    summary_manifest_chars: int = 2000
    summary_symbol_limit: int = 25
    summary_manifest_files: list[str] = [
        "pyproject.toml", "package.json", "Cargo.toml", "go.mod",
        "pom.xml", "build.gradle", "composer.json", "Gemfile",
    ]
    summary_readme_files: list[str] = ["README.md", "README.rst", "README.txt", "README", "readme.md"]

    # Limits used by later features
    max_repo_files: int = 500

    model_config = SettingsConfigDict(env_prefix="REPOGUIDE_", env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
