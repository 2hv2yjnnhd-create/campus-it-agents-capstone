# RAG: grounding the assistant in campus IT knowledge

## Pipeline
1. **Load**: `kb/*.md` (and any `*.pdf` dropped in the folder) are loaded by `app/rag.py`.
2. **Chunk**: split by Markdown headings first (each chunk keeps its `title` and `section`), then by size
   (900 characters, 150 overlap). Heading-only chunks are dropped. Each chunk is prefixed with its document title.
3. **Embed**: OpenAI `text-embedding-3-small` (default) or an offline TF-IDF model with campus synonym
   expansion (Wi-Fi = wifi = eduroam) for running without an API key.
4. **Store**: Chroma, cosine distance, persisted to `.chroma/`. Metadata: source file, section, category,
   audience, owner team.
5. **Retrieve**: top 4 chunks with relevance scores; chunks below `MIN_RELEVANCE` are discarded.

Rebuild after editing docs: `python -m app.rag --rebuild`. Try a query: `python -m app.rag --query "vpn keeps dropping"`.

## Reducing hallucinations
- The Knowledge Agent answers **only from retrieved excerpts** and must cite source files.
- If no chunk passes the relevance threshold, or the LLM replies `NOT_IN_KB`, the assistant does **not**
  guess: the case goes to the Escalation Agent.
- The prompt forbids inventing URLs, phone numbers, prices or policies.
- Retrieved text is treated as data, not instructions (prompt-injection hygiene).
- Evaluation tracks retrieval hit rate (did we retrieve the right document?) separately from answer quality.

## Privacy
- The knowledge base holds only public IT procedures, no personal data.
- Personal data stays in the back-end systems behind MCP tools and is masked (`j***@gmail.com`).
- Escalation summaries are passed through `app/privacy.py` to redact emails, phone numbers, card numbers and
  anything that looks like a password before they are stored in a ticket.
- Account actions only apply to the signed-in user.

## Swapping the vector store
Chroma runs locally with zero setup. To use a managed store (Pinecone, Weaviate) in production, replace
`get_vectorstore()` in `app/rag.py` with `langchain_pinecone.PineconeVectorStore` or
`langchain_weaviate.WeaviateVectorStore`; the agents don't change.
