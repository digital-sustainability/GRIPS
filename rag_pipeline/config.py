import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

# Repository root — overridable via env var so Docker can set PROJECT_ROOT=/app
# In practice Path(__file__).parent already resolves to /app inside the container.
PROJECT_ROOT = Path(os.getenv("PROJECT_ROOT", str(BASE_DIR)))


# ── MCP Server ────────────────────────────────────────────────────────────────
MCP_PORT = 8005
# Use environment variable for Docker networking, fallback to localhost for local dev
MCP_HOST = os.getenv("MCP_HOST", "localhost")
MCP_URL = f"http://{MCP_HOST}:{MCP_PORT}/mcp"

# ── API Keys ──────────────────────────────────────────────────────────────────
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

# ── LLM Models ────────────────────────────────────────────────────────────────
COORDINATOR_MODEL = os.getenv("COORDINATOR_MODEL", "anthropic/claude-sonnet-4-5")
CHECKER_MODEL = os.getenv("CHECKER_MODEL", "anthropic/claude-haiku-4-5")
EVALUATION_MODEL = os.getenv("EVALUATION_MODEL", "anthropic/claude-haiku-4-5")

# ── Embedding ─────────────────────────────────────────────────────────────────
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "qwen/qwen3-embedding-8b")
# Output vector dimension for the embedding model; must match index knn_vector dimension.
# qwen/qwen3-embedding-8b outputs 4096-dim vectors.
EMBEDDING_DIMENSIONS = int(os.getenv("EMBEDDING_DIMENSIONS", "4096"))

# ── OpenSearch ────────────────────────────────────────────────────────────────
OPENSEARCH_HOST = os.getenv("OPENSEARCH_HOST", "localhost")
OPENSEARCH_PORT = int(os.getenv("OPENSEARCH_PORT", "9200"))
OPENSEARCH_USER = os.getenv("OPENSEARCH_USER", "")
OPENSEARCH_PASSWORD = os.getenv("OPENSEARCH_PASSWORD", "")
OPENSEARCH_PDF_INDEX = "pdf_rag"
OPENSEARCH_WEB_INDEX = "web_rag"
OPENSEARCH_PIPELINE = "rag_hybrid_pipeline"
# "hybrid" = BM25 + kNN via RRF pipeline; "cosine" = pure kNN (cosine similarity only)
OPENSEARCH_SEARCH_MODE = os.getenv("OPENSEARCH_SEARCH_MODE", "hybrid")

# ── Tokenizer (for tiktoken-based chunking) ───────────────────────────────────
TOKENIZER_ENCODING = os.getenv("TOKENIZER_ENCODING", "cl100k_base")


# ── Web search ────────────────────────────────────────────────────────────────
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")

# ── Data paths ────────────────────────────────────────────────────────────────
INTERNAL_DOCS_PATH = BASE_DIR / "data" / "internal_docs"  # drop your PDFs here
USER_UPLOADS_PATH = BASE_DIR / "data" / "user_uploads"  # user-uploaded PDFs
SECTOR_DOCS_PATH = BASE_DIR / "data" / "sector_documents"  # per-sector ground-truth PDFs
OUTPUT_PATH = BASE_DIR / "data" / "outputs"
TRACES_PATH = BASE_DIR / "data" / "traces"

# ── Phoenix Arize Observability ────────────────────────────────────────────
PHOENIX_ENABLED = os.getenv("PHOENIX_ENABLED", "true").lower() == "true"
PHOENIX_ENDPOINT = os.getenv("PHOENIX_ENDPOINT", "http://localhost:6006/v1/traces")
PHOENIX_PROJECT_NAME = os.getenv("PHOENIX_PROJECT_NAME", "rag-pipeline")

# ── Logging ───────────────────────────────────────────────────────────────────
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()  # DEBUG | INFO | WARNING | ERROR
LOG_MAX_OUTPUT_CHARS = int(
    os.getenv("LOG_MAX_OUTPUT_CHARS", "800")
)  # truncate long tool outputs

# ── Pipeline thresholds ───────────────────────────────────────────────────────
GAP_THRESHOLD = 0.75        # avg cosine similarity below this → trigger web search (cosine mode)
HYBRID_GAP_THRESHOLD = 0.2  # avg RRF/hybrid score below this → trigger web search
MIN_VERIFIED_PAIRS = 1  # t: minimum pairs before accepting result
MAX_RETRIES = 1
SEMANTIC_SIMILARITY_THRESHOLD = 0.55  # SemanticChecker min cosine
PDF_CHUNK_SIMILARITY_THRESHOLD = 0.60  # PDF statement checker min cosine
CHUNK_SIZE = 1000  # max tokens per chunk (tiktoken cl100k_base)
CHUNK_OVERLAP = 100  # overlap tokens between chunks
MIN_TOKENS_PER_CHUNK = 20  # drop chunks shorter than this (noise filter)
MIN_CHUNK_CHARS = 50  # drop decoded chunks shorter than this after tiktoken split
EMBED_HEADING_PREFIX = True  # prepend section heading (and table marker) to embedded text
VISION_MODEL = os.getenv("VISION_MODEL", "anthropic/claude-haiku-4.5")  # model for table image description
VISION_MAX_TOKENS = int(os.getenv("VISION_MAX_TOKENS", "4096"))  # max output tokens for vision description calls
EMBED_IMAGE_TABLES = os.getenv("EMBED_IMAGE_TABLES", "true").lower() == "true"  # set false to skip vision calls
PDF_PARSER_STRATEGY = os.getenv("PDF_PARSER_STRATEGY", "docling")  # "docling" | "pypdf" | "llm"
PDF_PARSER_LLM_MODEL = os.getenv("PDF_PARSER_LLM_MODEL", VISION_MODEL)  # model used by LLMParser
PDF_PARSER_LLM_MAX_TOKENS = int(os.getenv("PDF_PARSER_LLM_MAX_TOKENS", "16384"))  # max output tokens for LLM OCR
GENERATOR_STRATEGY = os.getenv("GENERATOR_STRATEGY", "standard")
RAG_TOP_K = 25  # chunks fetched per RAG source
CROSS_SECTOR_ID = "produktuebergreifende_kriterien"  # always included alongside any sector query
CROSS_SECTOR_TOP_K = 10  # number of produktübergreifende chunks fed
QUERY_MAX_CHARS = 200  # max length for optimized web search queries
QUERY_OPTIMIZER_MAX_ATTEMPTS = 3  # max retry rounds for query optimizer
MAX_STATEMENT_PAIRS = 15  # target rows per generation; keep under model output token limit
TAVILY_MAX_RESULTS = 8  # max results to fetch from Tavily web search,
LLM_CHECKER_MAX_CHARS = 5000
SPAN_INPUT_MAX_CHARS = 2000  # truncation limit for OTel span input_value attributes
USE_RERANKER = False
RERANKER_MODEL = os.getenv("RERANKER_MODEL", "cohere/rerank-4-pro")
CHECKER_VERIFY_CONCURRENCY = 16 # max concurrent statement verifications
EVALUATION_CONCURRENCY = 5     # max concurrent evaluation LLM calls
ROW_VERIFY_CONCURRENCY = 8     # max concurrent row verifications in experimental pipeline

# ── HTTP ─────────────────────────────────────────────────────────────────────
HTTP_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# ── Generation: ToT shared ────────────────────────────────────────────────────
TOT_EXPLOIT_THRESHOLD: float = 8.0   # score >= this → EXPLOIT
TOT_EXPLORE_THRESHOLD: float = 5.0   # score >= this but < EXPLOIT → EXPLORE; below → STOP
TOT_L1_TEMPERATURE: float = 1.5      # temperature for L1 generation calls

# ── Generation: ToT BFS ───────────────────────────────────────────────────────
TOT_N_HANDLUNGSFELDER   = 5    # Handlungsfelder to generate (L1)
TOT_K_HF_CANDIDATES     = 3    # candidate HF sets generated at L1
TOT_N_VOTES_HF          = 3    # votes cast to rank L1 HF candidates
TOT_K_KRITERIEN         = 3    # criteria candidates per HF (L2)
TOT_N_KRITERIEN_PER_HF  = 3    # max criteria kept per HF → 5 × 3 = 15 total
TOT_K_AMBITION          = 2    # ambitionsniveau triplet candidates per criterion (L3)
TOT_BEAM_WIDTH          = 2    # beam states surviving into L2/L3
TOT_DEPENDENT_CONTEXT   = True # pass only per-HF facts to L2/L3

# ── Generation: ToT DFS ───────────────────────────────────────────────────────
DFS_N_HANDLUNGSFELDER   = 5    # Handlungsfelder to generate (L1)
DFS_K_KRITERIEN         = 5    # criteria candidates generated per HF (L2, pre-threshold)
DFS_N_PER_HF            = 3    # max criteria kept per HF → 5 × 3 = 15 total
DFS_MIN_CRITERIA_PER_HF = 2    # minimum kept before accepting HF result (else retry)
DFS_MAX_HF_RETRIES      = 1    # extra generation attempts per HF on low yield
DFS_K_AMBITION          = 2    # parallel triplet candidates for EXPLOIT mode (L3)
DFS_LAMBDA_ES           = 0.8  # θes multiplier: Early Stop = λes × mean(scores)
DFS_LAMBDA_DS           = 1.10 # θds multiplier: Deep Seek  = λds × mean(scores)
DFS_T_STAR              = 5    # after t* observations θes switches mean→percentile
DFS_EXPLORE_BAND_WIDTH  = 2.5  # minimum θds − θes gap
DFS_ES_PERCENTILE       = 0.80 # post-warm-up θes percentile of observed scores

# ── Generation: ToT Reverse BFS ───────────────────────────────────────────────
RTOT_K_KRITERIEN_CANDIDATES = 3     # parallel candidate criterion sets at L1
RTOT_N_KRITERIEN_PER_SET    = 15    # criteria per L1 set → 3 per HF × 5 HF
RTOT_N_VOTES_KRITERIEN      = 3     # votes to rank L1 criterion sets
RTOT_K_AMBITION             = 2     # ambitionsniveau triplets per criterion (L2)
RTOT_K_HF_CANDIDATES        = 3     # HF candidate names generated per group (L3)
RTOT_BEAM_WIDTH             = 2     # L1 sets surviving into L2/L3
RTOT_DEPENDENT_CONTEXT      = True  # pass only per-criterion facts downstream
RTOT_HF_GROUP_SIZE          = 3     # criteria per HF group → 15 ÷ 3 = 5 Handlungsfelder
RTOT_L1_OVERSAMPLE_FACTOR   = 1.5   # generate 1.5× criteria then filter to n_per_set
