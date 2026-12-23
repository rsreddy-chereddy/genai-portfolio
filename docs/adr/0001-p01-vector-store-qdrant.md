# ADR-0001: Use Qdrant as the vector store for p01

- **Status:** Proposed
- **Date:** 2026-12-23 (recorded after the fact: the code already uses Qdrant)
- **Scope:** [`p01-gcp-agentic-rag-security`](../../projects/p01-gcp-agentic-rag-security), through the shared helper in [`libs/aicommon`](../../libs/aicommon/src/aicommon/vectorstore.py)
- **Deciders:** Raja

## Context
p01 answers bank-policy questions from retrieved policy text. It embeds each question, fetches the top 10 chunks by cosine similarity, and re-ranks them to 4. The store has to work in three places: offline tests, a laptop, and Cloud Run.

Scale today is tiny: 2 sample policies, which make 2 chunks. A realistic policy library of 10,000 chunks at 768 dimensions (`text-embedding-005`) is about 30 MB of raw vectors, so **scale does not drive this decision**. Low traffic does: this is a portfolio service that sits idle most of the time.

## Decision drivers
1. Tests run offline, with no keys or cloud account, on the same store code as production.
2. No cost while idle.
3. Metadata filtering, for document-level access control later.
4. Low lock-in: the other projects run on AWS and Docker as well as GCP.
5. Few components outside the GCP trust boundary.

## Options considered
| Option | For | Against |
|---|---|---|
| **Qdrant** (in-memory / Docker / Cloud) | One client for tests, laptop and cloud. Payload filters. Open source and self-hostable. Free 1 GB cluster. | On Qdrant Cloud, policy text leaves the GCP project. Extra vendor and API key. |
| **Vertex AI Vector Search** | Google-managed, IAM, stays inside GCP. Built for large scale. | Deployed index nodes are billed per node hour, even with no queries. No in-process mode for tests. GCP only. |
| **pgvector on Cloud SQL** | Familiar SQL. Text, metadata and vectors in one transaction. IAM and private IP. | A running instance costs money while idle. Tests need a Postgres container. |
| **BigQuery vector search** | Serverless, no idle compute, GCP governance. A natural fit if policies already live in BigQuery. | Designed for analytical queries rather than low-latency lookups. No local mode for tests. |
| **FAISS or Chroma in the container** | Simplest, no network call. Enough for this corpus. | The index ships with, or is rebuilt by, each Cloud Run instance. Updating a policy means a redeploy or a sync job. |

## Decision
We will use Qdrant: in-memory for tests, Docker on a laptop, and Qdrant Cloud behind Cloud Run.

It is the only option here that meets drivers 1 and 2 together while keeping a path to 3 and 4. It is weakest on driver 5, which is acceptable only because the sample policies contain no customer data. **For a real bank's documents we would not use the free public cluster**; we would self-host Qdrant in the VPC or choose a GCP-native option.

## Consequences
**Better**
- The offline tests exercise the real Qdrant client and collection code, not a mock.
- Moving from laptop to cloud changes only `QDRANT_URL` and `QDRANT_API_KEY`.
- The same helper already serves p03, p05 and p09.

**Worse**
- Retrieved text crosses the GCP boundary, protected by TLS and one API key from Secret Manager.
- Free clusters are suspended after a week without use and deleted after four weeks if not reactivated. An idle demo will break; re-running ingestion rebuilds the index.
- The free tier is a single node with no uptime SLA.
- Changing the embedding model can change the vector size (768 to 1536 for OpenAI `text-embedding-3-small`), which needs a new collection and a full re-ingest.

**Follow-up work**
- [ ] **Make ingestion idempotent.** Points get random IDs, so ingesting twice stores every chunk twice (2 chunks became 4 points in a test on 2026-12-23). Use a deterministic ID from source and chunk number, and delete chunks for removed documents.
- [ ] Give the Cloud Run service a read-only Qdrant key, and keep the write key for ingestion.
- [ ] Add access metadata to the payload and filter on it at query time.

## Evidence
- **Tested 2026-12-23:** the 4 offline tests pass on in-memory Qdrant; duplicate points on re-ingest reproduced.
- **Read 2026-12-23:** [Qdrant Cloud pricing](https://qdrant.tech/pricing), [free-cluster suspension](https://qdrant.tech/documentation/cloud/create-cluster), [Pinecone's comparison page on Vertex AI Vector Search billing](https://www.pinecone.io/compare/vertex-ai/) (a competitor's page; confirm against Google's pricing before quoting).
- **Not tested:** no latency, recall or cost benchmark was run between the options. With 2 chunks and a top-k of 10, every query returns the whole corpus, so today's evaluation says nothing about retrieval quality.

## Revisit when
- Real or confidential policies are loaded, so data must stay inside the GCP perimeter.
- The corpus nears 1 million chunks: about 3 GB of raw vectors, beyond the free tier's 1 GB of RAM.
- Exact policy numbers or clause IDs are missed, and hybrid search is needed (p03 already does this).
- The project gains a Postgres database for other reasons, which removes most of pgvector's extra cost.
