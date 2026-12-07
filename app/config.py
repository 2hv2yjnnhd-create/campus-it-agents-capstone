"""Central configuration, read from environment variables (see .env.example)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# LLM provider: "openai", "anthropic", or "mock" (offline, rule-based; used for tests and demos without a key)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai").lower()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5-mini")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")

# Embeddings: "openai" (text-embedding-3-small) or "local" (TF-IDF, offline, no key needed)
EMBEDDINGS_PROVIDER = os.getenv("EMBEDDINGS_PROVIDER", "openai").lower()
OPENAI_EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")

KB_DIR = Path(os.getenv("KB_DIR", ROOT / "kb"))
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", ROOT / ".chroma"))
RETRIEVAL_K = int(os.getenv("RETRIEVAL_K", "4"))
# Minimum relevance (0-1) for a chunk to count as grounding. Below this the Knowledge Agent says it doesn't know.
MIN_RELEVANCE = float(os.getenv("MIN_RELEVANCE", "0.35" if EMBEDDINGS_PROVIDER == "openai" else "0.15"))

# Tool transport: "mcp" (spawn the campus-it MCP server over stdio) or "local" (call the same functions in-process)
TOOL_MODE = os.getenv("TOOL_MODE", "mcp").lower()

# Intake confidence below this goes to a human
MIN_INTAKE_CONFIDENCE = float(os.getenv("MIN_INTAKE_CONFIDENCE", "0.55"))

FEEDBACK_LOG = ROOT / "data" / "feedback.jsonl"
