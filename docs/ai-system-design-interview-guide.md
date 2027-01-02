# AI System Design Interview Guide

A daily study guide for designing production LLM systems out loud, under time pressure, with numbers and tradeoffs you can defend.

**If you have 25 minutes today:** do the [daily loop](#daily-loop). **If your interview is this week:** go to the [final-week plan](#final-week-plan).

### Labels used in this guide

| Label | Meaning | In an interview, say |
|---|---|---|
| **[A]** | Illustrative assumption: a round number chosen to practise with. Not a benchmark, a price quote or a measurement. | "I'll assume… please correct me." |
| **[P]** | Proposed: a design in this guide that nobody has built here. | "I would…" |
| **[I]** | Implemented: code for it exists in this repository. This does not mean it ran in production or at scale. | "I built…", then its limits |

Everything in the five architectures is **[P]** unless marked **[I]**. Every price, latency and hardware figure is **[A]** unless it names a source. Replace them with current vendor figures or your own measurements before using them outside practice.

## Contents

**Foundations**
1. [How to use this guide](#1-how-to-use-this-guide)
2. [The interview framework](#2-the-interview-framework)
3. [Requirements](#3-requirements)
4. [Estimation](#4-estimation)

**Worked architectures**

5. [Enterprise RAG](#5-enterprise-rag)
6. [Agent and tool workflows](#6-agent-and-tool-workflows)
7. [Model gateway and serving](#7-model-gateway-and-serving)
8. [Evaluation and observability](#8-evaluation-and-observability)
9. [Governance](#9-governance)

**Cross-cutting depth**

10. [Model choice and context](#10-model-choice-and-context)
11. [Caching](#11-caching)
12. [Failure and recovery](#12-failure-and-recovery)
13. [Safety, permissions and PII](#13-safety-permissions-and-pii)
14. [Rollout](#14-rollout)
15. [Tradeoff cheat sheet](#15-tradeoff-cheat-sheet)

**Practice**

16. [Question bank with answers](#16-question-bank-with-answers)
17. [Exercises](#17-exercises)
18. [Daily practice plan](#18-daily-practice-plan)
19. [Using this portfolio as evidence](#19-using-this-portfolio-as-evidence)
20. [References](#20-references)

---

## 1. How to use this guide

Reading builds recognition; interviews test recall. So use each section in this order:

1. Read the prompt at the top of an architecture. Close the guide.
2. Spend 10 minutes drawing your own design and writing three numbers.
3. Open the guide and compare. Write down only what you missed.
4. Explain the missed part aloud in 60 seconds, without notes.
5. Revisit your misses after 1, 3 and 7 days.

You are ready when you can take an unfamiliar prompt and, without notes, produce requirements, an estimate, a diagram, two deep dives, a failure story and an evaluation plan in 45 minutes.

## 2. The interview framework

Use the same seven steps every time. The timings suit a 45-minute interview with about 5 minutes lost to introductions and questions.

| Step | Minutes | What you produce | Sentence to start with |
|---|---|---|---|
| 1. Frame | 4 | User, decision being supported, cost of a wrong answer | "Who uses this, and what happens when it's wrong?" |
| 2. Requirements | 4 | 3–5 functional, 4 measurable non-functional, explicit non-goals | "Let me fix scope and targets." |
| 3. Estimate | 4 | Peak QPS, tokens, storage, cost per request | "Rough numbers, to see what dominates." |
| 4. High-level design | 8 | One diagram: write path, read path, trust boundaries | "I'll trace one request end to end." |
| 5. Deep dives | 12 | Two components in detail, chosen by risk | "The riskiest parts are X and Y. I'll start with X." |
| 6. Quality and failure | 5 | Eval plan, top failure modes, degraded behaviour | "Here's how I'd know it's broken." |
| 7. Rollout and tradeoffs | 3 | Release stages, what you gave up, what changes at 10× | "The main thing I traded away is…" |

### Three habits that separate strong answers

- **Start with the simplest thing that could work.** Ask whether you need an LLM, then retrieval, then an agent. Add each only when you can name the requirement that forces it.
- **Give a decision, a reason and a reversal condition.** "Hybrid retrieval, because users search by clause number and by meaning. If logs show almost no identifier queries, I'd drop the lexical index."
- **Separate probabilistic from deterministic work.** The model reads, drafts and proposes. Code checks permissions, limits, arithmetic and state changes.

### Self-scoring rubric

Score 0 to 2 per row after each mock: 0 is missing, 1 is mentioned, 2 is specific and justified.

| Dimension | What earns a 2 |
|---|---|
| Framing | Named the user, the harm from errors and at least one non-goal |
| Estimation | Numbers changed a design decision |
| Architecture | Read and write paths, data stores and trust boundaries are all clear |
| AI depth | Explained retrieval, context or serving mechanics, not just product names |
| Evaluation | Dataset, metric, threshold and what happens on failure |
| Reliability | Specific failure, detection, degraded mode and recovery |
| Security | Permissions enforced outside the model; injection treated as unsolved |
| Communication | Prioritised, checked in with the interviewer, handled a changed requirement |

A total of 12 out of 16 or more, on an unseen prompt, is a reasonable personal bar. It is a study target, not a hiring threshold.

## 3. Requirements

### Questions worth asking

Pick five or six. Asking all of them wastes your time.

| Area | Question | Why the answer changes the design |
|---|---|---|
| Harm | What is the worst plausible wrong answer? | Sets the need for citations, abstention and human review |
| Action | Does it only answer, or change something? | Writes need approval, idempotency and an audit trail |
| Data | What sources, how many, how fast do they change? | Sets ingestion style and freshness target |
| Access | Can every user see every document? | Decides index layout, filtering and cache keys |
| Latency | Interactive, or can it be a job? | Interactive needs streaming; jobs can batch cheaply |
| Volume | Users, requests per day, peak shape? | Sets quota, concurrency and hosted versus self-hosted |
| Constraints | Data residency, approved vendors, retention? | Can rule out a model or region immediately |
| Success | What does the business measure today? | Gives you a baseline to beat |

### Turn adjectives into targets

| Vague | Testable **[A]** |
|---|---|
| "Accurate" | At least 90% of golden-set answers judged correct by the domain rubric, and at least 95% of cited claims supported by the cited passage |
| "Fast" | p95 time to first token under 2 s; p95 full answer under 10 s |
| "Fresh" | 95% of source changes searchable within 15 min; access revocations enforced within 1 min |
| "Secure" | Zero cross-tenant results in the release suite, plus authorization enforced in code |
| "Reliable" | 99.5% monthly availability; retrieval-only mode when generation is down |
| "Affordable" | Under $0.01 per answered question, and a hard daily budget per tenant |

Note the separate freshness targets. A late document is an inconvenience, but a late revocation is a data leak.

## 4. Estimation

The purpose is to find what dominates and let it steer the design. Use round numbers and say the units.

### Formulas to memorise

| Quantity | Formula |
|---|---|
| Average QPS | requests per day ÷ active seconds per day |
| Peak QPS | average × peak factor |
| Chunks per document | 1 + ⌈(doc tokens − chunk size) ÷ (chunk size − overlap)⌉ |
| Vector storage | chunks × dimensions × bytes per dimension, plus index and payload overhead |
| Cost per request | input tokens × input price + output tokens × output price |
| Full response time | time to first token + output tokens ÷ decode speed |
| Concurrent requests (Little's law) | arrival rate × average time in system |
| Tokens per minute (TPM) | peak QPS × tokens per request × 60 |
| KV cache per token | 2 × layers × KV heads × head dimension × bytes per value |
| Serial availability | product of each required dependency's availability |

### Worked example: internal knowledge assistant

All inputs are **[A]**.

**Traffic.** 20,000 employees, 30% active daily, 8 questions each: 48,000 questions per day. Over a 10-hour working window that is 1.33 QPS on average. With a peak factor of 5, about **6.7 QPS**.

*So what:* the web tier is trivial. Model quota and latency are the hard parts.

**Corpus.** 500,000 documents of 2,500 tokens. With 500-token chunks and a 75-token overlap, the stride is 425: 1 + ⌈2,000 ÷ 425⌉ = 6 chunks each, or **3 million chunks**.

- Raw vectors at 1,024 dimensions, float32: 3M × 4,096 bytes ≈ **12.3 GB**. With int8 quantisation, about 3.1 GB.
- Index links, payload and replicas add more. Measure this in your chosen store.
- Embedding the corpus: up to 1.5 billion tokens. At $0.10 per million, about $150.

*So what:* it fits on one large node, so you'd replicate for availability, not size. Re-embedding is cheap in money, so the difficulty is a safe index cutover.

**Tokens and cost.** One answer uses:

| Part | Tokens |
|---|---|
| System prompt and rules | 800 |
| Conversation history | 700 |
| 6 chunks × 500 | 3,000 |
| Question | 100 |
| **Input** | **4,600** |
| **Output** | **350** |

At $1 per million input tokens and $5 per million output tokens: $0.0046 + $0.00175 = **$0.00635 per answer**, about $305 per day, or $6,700 per 22-day month.

*So what:* retrieved chunks are the largest input item. Caching the 800-token prefix at a 90% discount saves only about 11%, while a better reranker that halves the chunks saves about 24%.

**Quota.** 6.67 QPS × 4,950 tokens × 60 ≈ **2.0 million TPM** at peak. Compare that with your provider quota before drawing anything else.

**Latency.** Target: p95 time to first token under 2 s.

| Stage | Budget (ms) |
|---|---|
| Gateway and authentication | 30 |
| Input checks | 50 |
| Query rewrite (small model) | 300 |
| Query embedding | 40 |
| Lexical and vector search, in parallel | 80 |
| Reranking | 120 |
| Prompt assembly | 10 |
| Model time to first token | 700 |
| **Total** | **1,330** |
| **Headroom** | **670** |

Then 350 tokens at 60 tokens per second takes about 5.8 s more, so the full answer lands near 7.2 s.

*So what:* stream the output, and skip query rewriting when there is no history. Also say this aloud: stage p95s do not add up to the end-to-end p95. The budget is a planning tool, and you'd verify it with traces and a load test.

**Concurrency.** 6.67 QPS × 6.5 s of model time ≈ **44 concurrent generations**.

### Common estimation mistakes

- Averaging over 24 hours when users work 10.
- Ignoring output tokens, which usually cost more each and dominate total time.
- Treating an agent as one call. Input is resent at every step, so it grows faster than linearly ([exercise 3](#exercise-3-agent-cost)).
- Forgetting tokens from retries, judges, guard models and evaluation runs.

---

## 5. Enterprise RAG

> **Prompt.** Design an assistant that answers employees' questions from internal documents. Documents have access restrictions and change daily. Answers need citations.

### Scope

**Functional:** answer with citations, support follow-up questions, say "I don't know", respect document permissions, collect feedback.
**Non-functional [A]:** the numbers from [section 4](#4-estimation).
**Non-goals:** taking actions, answering from general knowledge, replacing the document system.

**Should this be RAG?** RAG fits when knowledge changes, is access-controlled or needs citations. Fine-tuning mainly teaches behaviour and format, and offers no per-user access control over what it memorised. If the whole corpus fits comfortably in a prompt, try that with prompt caching first. For counts and totals, query a database.

### Architecture

```mermaid
flowchart TB
    subgraph W["Write path, asynchronous"]
        SRC["Sources<br/>wiki, files, tickets"] --> CDC["Change feed<br/>plus periodic full reconcile"]
        CDC --> Q["Queue"]
        Q --> PARSE["Parse, OCR, tables"]
        PARSE --> PII["Classify and redact PII"]
        PII --> CH["Chunk with headings,<br/>version and ACL"]
        CH --> EMB["Embed"]
        Q -.->|"repeated failure"| DLQ["Dead-letter queue"]
    end

    subgraph S["Stores"]
        IDX[("Search index<br/>lexical and vector")]
        ACL[("Permission store")]
    end

    subgraph R["Read path, interactive"]
        U["User"] --> API["API<br/>verify identity"]
        API --> IN["Input checks"]
        IN --> RW["Rewrite if follow-up"]
        RW --> RET["Hybrid retrieve<br/>filter by ACL in query"]
        RET --> RR["Rerank and recheck access"]
        RR --> GATE{"Enough evidence?"}
        GATE -->|"no"| ABS["Abstain and<br/>suggest a contact"]
        GATE -->|"yes"| GEN["Generate with citations"]
        GEN --> OUT["Validate citations<br/>and output"]
        OUT --> ANS["Answer with sources"]
    end

    CH --> IDX
    EMB --> IDX
    CDC -->|"permission changes, fast lane"| ACL
    ACL --> RET
    ACL --> RR
    IDX --> RET
```

**Trace one request aloud.** The API verifies the user's token and gets their groups from the identity provider, never from the request body. A follow-up such as "what about contractors?" becomes a standalone question. Lexical and vector searches run in parallel with an access filter, their rankings are fused, and a reranker picks the best six chunks. If the evidence is weak, the system abstains. Otherwise the model answers from numbered passages, and code checks that every citation refers to a passage it was given.

### Deep dive: ingestion

- **Detect changes** with source events, plus a scheduled full reconcile because events get lost. Compare content hashes to avoid re-embedding unchanged text.
- **Make writes idempotent.** Use a deterministic chunk ID such as `hash(tenant, doc_id, version, chunk_no)`.
- **Replace versions safely.** Write the new version's chunks, switch the document's active version, then delete the old ones. Overwriting by position alone leaves stale tail chunks when a document shrinks: [p05's `ingest`](../projects/p05-enterprise-rag-aws/app/rag.py) **[I]** has this gap, because its IDs use tenant, filename and position and it never deletes leftovers.
- **Propagate deletes** to the index, caches, evaluation copies and traces. Test this path; it is commonly forgotten.
- **Separate the permission lane** from content processing. A revocation must not wait behind a 300-page OCR job.
- **Quarantine bad parses.** Track empty-text rate and characters per page. A scanned PDF that yields no text will otherwise fail silently.

### Deep dive: chunking

| Strategy | Good for | Weakness |
|---|---|---|
| Fixed size with overlap | Baseline, uniform prose | Cuts through tables and clauses |
| Structure-aware (headings, clauses) | Policies, manuals, contracts | Needs reliable parsing |
| Parent–child: search small, return the section | Precise matching with fuller context | More tokens and more bookkeeping |
| Semantic boundaries | Long unstructured text | Extra compute; gains must be proven on your data |
| Contextual prefix (title and section added to each chunk) | Chunks that are ambiguous alone | Larger index; ingest cost if a model writes the prefix |

**Default answer [P]:** structure-aware chunks of 300 to 600 tokens, with title and section path prefixed, small overlap, and tables kept whole. Then tune against retrieval recall on a labelled set. Small chunks match precisely but lose context; large chunks keep context but blur the embedding and cost more.

### Deep dive: hybrid retrieval and reranking

- **Lexical search (BM25)** finds exact terms: error codes, clause numbers, product names.
- **Vector search** finds meaning: "time off for a new baby" matches "parental leave".
- **Fusion.** Their scores are on different scales, so do not add them raw. Reciprocal Rank Fusion (RRF) uses only ranks: `score(d) = Σ 1 / (k + rank)`, commonly with k = 60.
- **Reranking.** A cross-encoder reads the query and passage together, so it judges relevance better than comparing two separate embeddings. It is too slow for the whole corpus, so use it on the top 50 to 100 candidates.

**RRF by hand, k = 60.** Chunk A ranks 1st lexically and 8th by vector: 1/61 + 1/68 = 0.0311. Chunk B ranks 3rd in both: 2/63 = 0.0317. Chunk C ranks 1st by vector only: 1/61 = 0.0164. **B wins**, because fusion rewards agreement.

**Diagnose in order.** If the right chunk is not in the candidates, fix parsing, chunking or retrieval; a reranker cannot rescue what was never fetched. If it is in the candidates but not the final set, fix reranking. If it is in the prompt but the answer is wrong, fix the prompt or model.

### Deep dive: permissions in retrieval

| Approach | Strength | Weakness |
|---|---|---|
| Filter inside the search query | Only permitted chunks compete for top-k | Very selective filters can hurt approximate search recall or speed |
| Filter after top-k | Simple | Restricted users may get few or no results; leaks if one code path forgets |
| Index per tenant | Strong isolation, easy deletion | Costly with many small tenants |

**Default [P]:** separate indexes or partitions by tenant, group filters inside the query, and a final check against the permission store before prompting. The final check covers stale index metadata.

**Worked bug hunt [I].** [p03's `hybrid.py`](../projects/p03-secure-hybrid-rag-gcp/app/hybrid.py) enforces access before the model sees anything, which is safe. But it takes the top 20 from each search *and then* filters. If all 20 belong to other groups, a user with a relevant permitted document at rank 21 is told nothing was found. That is a recall bug, not a leak. The fix is to push the filter into both searches. This is an excellent interview story: safe, but incomplete.

### Failure modes

| Failure | Detection | Response |
|---|---|---|
| Reranker unavailable | Fallback counter, latency | Keep fused order, alert; never fall back silently |
| Vector index unavailable | Health check, error rate | Lexical-only mode with a notice |
| Model unavailable | Gateway errors | Return ranked passages without generated text |
| Permission store unavailable | Error rate | **Fail closed**: no restricted content |
| Ingestion lag | Age of oldest unprocessed change | Scale workers, show "as of" dates |
| Conflicting documents | Same topic, different versions | Prefer the effective version, show both sources |

### Tradeoffs to state

- Validating the full answer before display blocks streaming. For low-risk use, stream and validate citations at the end. For high-risk use, buffer and accept the wait.
- An abstention threshold trades wrong answers for unhelpful ones. Set it with the domain owner using labelled examples.
- One hybrid search engine is simpler to run. Separate lexical and vector stores can be tuned independently but may drift out of sync.

### Likely probes

<details><summary>Would a long context window make RAG unnecessary?</summary>

Not here. 500,000 documents will not fit, and sending more text costs more on every call. Models can also use information unevenly across long inputs. Retrieval also gives per-user access control and citations. For a small, stable, uniformly accessible corpus, I would use long context with prompt caching instead.
</details>

<details><summary>How do you change the embedding model?</summary>

Vectors from different models are not comparable, so I build a second index alongside the first. I dual-write new changes, backfill, compare retrieval recall on the golden set, shadow live queries, then switch an alias. I keep the old index until the rollback window closes.
</details>

<details><summary>Users say answers are wrong. Where do you start?</summary>

I sample failures and label the stage: missing document, bad parse, not retrieved, badly ranked, or wrong generation. Traces with chunk IDs make that possible. I fix the largest bucket and add those cases to the regression set.
</details>

---

## 6. Agent and tool workflows

> **Prompt.** Design an assistant that resolves customer order issues: look up orders, explain policy, cancel orders and issue refunds.

### Scope

**Functional:** read orders, explain policy, propose and execute cancellations and refunds, hand off to a person.
**Critical requirement:** no unauthorised or duplicate refunds.
**Non-goals:** changing payment details, handling legal complaints.

**Should this be an agent?** Pick the lowest rung that meets the need:

| Rung | Use when | Cost of climbing |
|---|---|---|
| 1. Plain code | Rules are known | None |
| 2. One model call | Read or write language once | Non-determinism |
| 3. Fixed workflow with model steps | Steps known, content varies | More calls |
| 4. Router to several workflows | A few distinct intents | Misrouting |
| 5. Agent loop with tools | The path truly depends on what it finds | Variable cost, harder testing |
| 6. Multiple agents | Separate permissions or parallel, independent work | Coordination, duplicated context |

**Position:** a router plus fixed workflows for cancel and refund, with a bounded agent loop only for open-ended investigation using read-only tools.

**Why fewer steps matter.** If each step independently succeeds 95% of the time, 8 steps succeed 0.95⁸ ≈ 66% of the time. At 99% it is about 92%. Real steps are not independent and agents can recover, so use this for intuition only.

### Architecture

```mermaid
flowchart TB
    U["Customer, signed in"] --> API["API<br/>session and identity"]
    API --> ORCH["Orchestrator<br/>step, time and cost limits"]
    ORCH <--> ST[("Durable workflow state")]
    ORCH <-->|"untrusted proposals"| LLM["Model"]

    subgraph TB1["Enforced in code"]
        TG["Tool gateway<br/>schema, identity, rate limits"]
        POL{"Policy engine"}
        APP["Human approval<br/>bound to exact arguments"]
        EXE["Executor<br/>idempotency key"]
    end

    ORCH -->|"tool request"| TG
    TG --> POL
    POL -->|"read, allowed"| RD["Read tools"]
    POL -->|"write, low risk"| EXE
    POL -->|"write, high risk"| APP
    POL -->|"denied"| NO["Refuse and log"]
    APP -->|"approved"| EXE
    EXE --> SYS["Order and payment systems"]
    SYS --> REC["Reconciler"]
    REC --> ST
    RD -->|"result treated as data"| ORCH
    TG -.-> AUD[("Audit log")]
    POL -.-> AUD
    EXE -.-> AUD
```

### The write path in detail

```mermaid
sequenceDiagram
    participant M as Model
    participant O as Orchestrator
    participant P as Policy
    participant H as Reviewer
    participant E as Executor
    participant Pay as Payment system
    M->>O: propose refund(order 123, 40.00)
    O->>O: validate schema, load order from source of truth
    O->>P: user, action, amount, order state
    P-->>O: approval required
    O->>O: save state, release worker
    O->>H: show exact action, evidence and risk
    H-->>O: approve this action hash
    O->>P: recheck, state may have changed
    P-->>O: allow
    O->>E: execute with idempotency key
    E->>Pay: refund
    Pay--xE: timeout, outcome unknown
    E->>Pay: look up by idempotency key
    Pay-->>E: already refunded
    E-->>O: success, recorded once
```

**The key moment is the timeout.** It means "unknown", not "failed". Blind retry can refund twice. Reuse the same idempotency key, or query the outcome first. If the payment system supports neither, send the case to manual reconciliation.

### Deep dive: tool design

- **Narrow tools.** Offer `cancel_order(order_id, reason)`, not `run_sql(query)`.
- **Never let the model supply identity.** The customer ID comes from the session. The order ID comes from the model and is checked for ownership.
- **Separate propose from commit** for anything hard to undo.
- **Return useful errors.** "Order already shipped; cancellation unavailable" helps the model recover. A stack trace does not, and it leaks detail.
- **Keep results small.** Return needed fields and a pagination cursor.
- **Load few tools.** Many similar tools increase wrong selections and prompt size.

A tool protocol such as the Model Context Protocol (MCP) standardises how tools are described and called. It does not by itself decide whether *this user* may refund *this order*. You still need authorization, server vetting and version pinning.

### Deep dive: state and memory

| Kind | Example | Store | Lifetime |
|---|---|---|---|
| Working context | Current messages, tool results | Prompt | One run |
| Workflow state | "Awaiting approval for refund 40.00" | Durable database | Until complete |
| Long-term memory | "Prefers email" | User-scoped store | Explicit TTL, viewable, deletable |

Never treat the transcript as the system of record. Memory is also an attack surface: text saved from an untrusted page can influence later sessions. Record its source, limit what can be written, and never store permissions in it.

### Failure modes

| Failure | Control |
|---|---|
| Infinite or wandering loop | Limits on steps, time and money; stop on repeated identical calls |
| Worker crash mid-run | Checkpoint after each step; resume with the same idempotency key |
| Injection in a tool result | Mark as data, restrict tools, require policy checks on writes |
| Stale approval | Bind to an argument hash, add expiry, recheck policy before execution |
| Partial multi-system change | Saga with compensating actions; reconcile |
| Claims success without acting | Build the confirmation from the executor's record, not the model's text |

### Portfolio evidence [I]

- [p08](../projects/p08-fde-legacy-integration) wraps a simulated legacy order system with ownership checks, confirmed writes and a return window enforced in code.
- [p11](../projects/p11-bank-accounts-payable) uses the model only to read invoices. Rules, policy and named people make payment decisions. Its cases live in memory, so it does **not** demonstrate the durable workflow above.
- [p13](../projects/p13-ecommerce-refund-agents) uses an asymmetric policy: the system may approve or ask for information, but never rejects on its own.

### Likely probes

<details><summary>When would you use multiple agents?</summary>

When there is a real boundary: different permissions, independent work that can run in parallel, or context that would not fit together. I would first compare against one agent with good tools, because each hand-off can lose information and multiplies tokens and failure points.
</details>

<details><summary>How do you test an agent?</summary>

I run it against a sandbox with seeded state and grade the final state: was the right order refunded, once, for the right amount? I also check forbidden actions, steps, cost and latency. Because runs vary, I repeat each case and report the pass rate. I do not require one exact path when several are valid.
</details>

<details><summary>Can a system prompt stop unauthorised refunds?</summary>

No. It lowers the likelihood, but it is not an access control. The executor must reject the call even if the model is fully compromised.
</details>

---

## 7. Model gateway and serving

> **Prompt.** Forty internal applications call several model providers directly. Design a shared gateway, and decide whether to host any models ourselves.

### Scope

**Functional:** one API, model aliases, authentication, quotas, routing, fallback, usage records.
**Non-functional [A]:** under 30 ms p95 added before the first token; no single-instance failure takes it down; spend attributed to a team.
**Non-goals:** application prompts, business logic, retrieval.

### Architecture

```mermaid
flowchart TB
    APPS["Applications"] --> LB["Load balancer"]
    LB --> GW

    subgraph GW["Gateway data plane, stateless replicas"]
        AU["Authenticate workload"] --> LIM["Reserve token quota<br/>and budget"]
        LIM --> PO["Policy<br/>data class, region, model"]
        PO --> RT["Resolve alias<br/>and route"]
        RT --> ST["Stream, meter,<br/>settle usage"]
    end

    CP["Control plane<br/>versioned config, approvals"] -.->|"signed snapshot"| GW
    LIM <--> CTR[("Shared counters")]
    RT --> PA["Provider A"]
    RT --> PB["Provider B"]
    RT --> SH

    subgraph SH["Self-hosted serving"]
        RTR["Queue and<br/>cache-aware router"] --> R1["Replica 1<br/>continuous batching"]
        RTR --> R2["Replica 2<br/>continuous batching"]
        REG[("Model registry")] -.-> R1
        REG -.-> R2
    end

    ST -.->|"async events"| USE[("Usage and traces")]
    USE --> FIN["Cost, SLO and<br/>anomaly dashboards"]
```

### Deep dive: gateway mechanics

**Aliases, not model names.** Applications request `support-chat-standard`. The control plane maps it to a pinned model version. Upgrades become a tested config change, but a new model can still change behaviour, so an alias change needs an evaluation gate.

**Token-aware limits.** Request counts are a poor measure when one call uses 200 tokens and another 100,000. Reserve estimated input plus maximum output, then refund the unused part when the response ends. Limit by team, by user and by concurrency.

**Retries.** Retry only temporary errors such as 429, 503 and connection failures. Use exponential backoff with jitter, respect `Retry-After`, and cap total retries. Retry in **one layer**: three layers making 3 attempts each can turn one request into 27.

**Fallback.** A backup must be approved for the same data class and region, support the same features (tools, schemas, context size), and pass the same evaluation. Otherwise an outage becomes a compliance or quality incident.

**Streaming changes failover.** Before the first token you can switch providers invisibly. Afterwards you can't join two models' output, so end with a clear error and let the client restart.

**When the gateway's own dependencies fail:**

| Dependency | Behaviour | Reason |
|---|---|---|
| Control plane | Continue on last known good snapshot | Not needed per request |
| Shared counters | Small local limits per replica | Bounded overspend beats a full outage |
| Usage pipeline | Buffer durably, reconcile with provider bills | Do not block users on reporting |
| Identity or data policy | Fail closed | Wrong routing could expose data |

### Deep dive: how serving works

A request has two phases:

- **Prefill** processes the whole prompt. It is compute-heavy and drives time to first token.
- **Decode** produces one token at a time. It is typically limited by memory bandwidth and drives time per output token.

| Technique | What it does | What it costs |
|---|---|---|
| Continuous batching | Requests join and leave the batch at each step | Larger batches raise throughput but can slow each user |
| Paged KV cache | Reduces wasted cache memory, so more requests fit | Requests are preempted under pressure |
| Prefix caching | Reuses computation for identical prompt beginnings | Needs stable prefixes and cache-aware routing |
| Quantisation | Shrinks weights or cache | Possible quality loss; evaluate on your task |
| Speculative decoding | A draft proposes tokens, the main model verifies | Benefit falls when acceptance is low or load is high |
| Chunked prefill | Stops long prompts from stalling others | Tuning; may lengthen the long prompt's own wait |
| Split prefill and decode | Scales each phase separately | KV cache transfer and more operations |

**Sizing memory [A].** For a model with 80 layers, 8 KV heads, a head dimension of 128 and 2-byte values:

- KV cache per token: 2 × 80 × 8 × 128 × 2 = 327,680 bytes (320 KiB).
- A request of 4,950 tokens needs about 1.62 GB.
- 44 concurrent requests need about **71 GB**, before any prefix sharing.
- If the weights take 70 GB, the total is about 141 GB plus runtime overhead.

*So what:* at this concurrency the cache needs as much memory as the model. This proves only that it *fits*. Throughput and latency need a load test using your real prompt and output lengths.

**Autoscaling.** Scale on queue wait, pending tokens and cache usage; GPU utilisation can look high under healthy batching. Loading weights is slow, so keep warm spare capacity and shed low-priority work first.

### Deep dive: hosted or self-hosted?

Start with hosted, unless a hard constraint such as residency, isolation or a custom model rules it out.

**Break-even [A].** Section 4's workload costs about $6,700 per month hosted. Two self-hosted replicas at $8 per hour each cost 2 × 8 × 730 = $11,680 per month. Infrastructure breaks even at about **1.7×** that volume, *if* two replicas can carry it and quality is equal. Engineering and on-call time move the point further out.

Self-hosting suits steady, high utilisation. Hosted suits spiky demand and fast model changes. A mix is common: hosted for hard tasks, self-hosted small models for high-volume classification or embeddings.

### Failure modes

| Failure | Control |
|---|---|
| Provider returns 429 for everyone | Per-team quotas, priority queues, reserved capacity |
| Provider is slow, not down | Deadline, circuit breaker on latency, route away |
| One tenant sends huge prompts | Token limits, separate long-context pool |
| Bad config release | Versioned snapshot, canary, one-step rollback |
| GPU replica dies mid-stream | Clear error; client retries if safe |
| Gateway outage | Multiple zones, small critical path, tested break-glass access |

### Portfolio evidence [I]

[p11](../projects/p11-bank-accounts-payable) and [p12](../projects/p12-governed-exec-chatbot) include LiteLLM proxy configuration for aliases, fallback, timeouts and a budget. [p13](../projects/p13-ecommerce-refund-agents) routes through Bifrost. These configure existing gateways. This repository's committed projects do not show a custom gateway data plane or a self-hosted GPU cluster, so present those as **[P]**. A separate gateway project was in progress when this was written; it was not reviewed, and nothing here describes it.

### Likely probes

<details><summary>Isn't the gateway a single point of failure?</summary>

It is a shared dependency, so I keep the request path small and stateless, run replicas across zones, and use cached config. Accounting is asynchronous. I accept some shared risk in return for quotas, audit and faster failover, and I test the break-glass route.
</details>

<details><summary>How do you route between cheap and expensive models?</summary>

I start with a fixed route per task, because it is predictable. If traffic is mixed, I test a classifier or a cascade that escalates when a checkable signal fails, such as schema validation. A model's stated confidence is a weak signal. I compare cost per *successful* task, including escalations.
</details>

<details><summary>Time to first token doubled but decode speed is unchanged. Why?</summary>

I look before decoding starts: queue wait, longer prompts, a lower prefix-cache hit rate, or slower retrieval upstream. I'd split the trace into queue, prefill and upstream time, then check recent prompt or routing changes. A changed prompt prefix is a common suspect.
</details>

---

## 8. Evaluation and observability

> **Prompt.** An assistant is live. The team ships prompt changes weekly and can't tell whether they help. Design evaluation and monitoring.

### Architecture

```mermaid
flowchart LR
    subgraph OFF["Before release"]
        GS[("Versioned datasets<br/>golden, edge, attack")] --> RUN["Eval runner"]
        CAND["Candidate<br/>prompt, model, index"] --> RUN
        RUN --> DET["Code checks"]
        RUN --> JUD["Calibrated judge"]
        RUN --> HUM["Human sample"]
        DET --> G{"Release gate"}
        JUD --> G
        HUM --> G
    end

    G -->|"fail"| CAND
    G -->|"pass"| CAN["Shadow, then canary"]

    subgraph ON["In production"]
        CAN --> APP["Application"]
        APP --> TR["Redacted traces"]
        APP --> FB["User outcomes"]
        TR --> SAMP["Stratified sample"]
        FB --> SAMP
        TR --> MON["SLO and cost alerts"]
        MON -->|"breach"| RB["Roll back"]
    end

    SAMP --> LAB["Expert labelling"]
    LAB -->|"new cases"| GS
```

### What to measure

| Layer | Metric | Question it answers |
|---|---|---|
| Retrieval | Recall@k | Did we fetch the needed evidence? |
| Retrieval | Precision@k, MRR, nDCG | Is the useful evidence near the top? |
| Generation | Faithfulness | Is each claim supported by the context? |
| Generation | Correctness | Does it match the reference or rubric? |
| Generation | Abstention precision and recall | Does it refuse when, and only when, it should? |
| Agent | Task success, forbidden actions, cost per success | Did the right thing happen safely? |
| System | TTFT, time per token, error rate, fallback rate | Is it fast and available? |
| Business | Resolution, reopen and escalation rates | Did it help? |

**Faithful is not the same as correct.** An answer can be fully supported by an outdated policy. Measure both.

### Deep dive: building the dataset

1. Start with 50 to 100 real or expert-written questions. Synthetic questions fill gaps; they do not represent users.
2. Stratify by intent, difficulty, language, document type and access level. Include unanswerable questions and attacks.
3. Label the supporting passage as well as the answer, so you can score retrieval separately.
4. Version it and keep a held-out part that nobody tunes against.
5. Add every meaningful production failure as a regression case.

**Sample size matters.** For an observed pass rate near 90%, the approximate 95% margin is:

| Cases | Margin |
|---|---|
| 25 | ±12 points |
| 200 | ±4 points |
| 1,000 | ±2 points |

So a 2-point gain on 200 cases may be noise. Run both versions on the same cases and compare pairs, which is more sensitive. Also, zero failures is not zero risk: 0 in 300 independent trials still allows a true rate of up to about 1% at 95% confidence.

### Deep dive: model as judge

Use code where code can decide: schema, citations, numbers, final state. Use a judge for meaning.

- Ask narrow yes-or-no questions with a rubric and evidence. Avoid "rate this 1 to 10".
- Calibrate against expert labels. Report agreement beyond chance (for example Cohen's kappa) and the judge's false-pass rate on serious errors.
- Watch for known biases: position, length and preference for similar models. Randomise order in pairwise tests.
- Pin the judge version. If it changes, re-score the baseline.
- **Count judge failures separately.** Never fill in a default score. In [p08's `online_eval.py`](../projects/p08-fde-legacy-integration/eval/online_eval.py) **[I]**, an unparseable judge reply defaults to a neutral "helpful: 3" and counts as grounded. A broken judge could therefore look like acceptable quality. Reporting a judge error rate is the fix.

### Deep dive: tracing and alerts

One trace per request, one span per stage. Record the versions of prompt, model, index and policy; chunk IDs and scores; tokens, cost and latency; fallback flags and decisions. Without versions you cannot explain a regression.

Traces contain user data. Redact before export, restrict access, set a retention period, and prefer IDs over full text.

| Signal | Alert example **[A]** | First action |
|---|---|---|
| Availability | Fast error-budget burn | Page; check provider status and last deploy |
| TTFT p95 | Above 2 s for 10 min | Compare spans with yesterday |
| Fallback rate | Above 5% | Find the failing component |
| Abstention rate | Doubles in a day | Check index freshness and filters |
| Cost per request | 50% above baseline | Check prompt size, loops and cache hits |
| Cross-tenant canary | Any hit | Security incident; disable the path |

**Cost of judging [A].** Judging every answer with a small model (3,550 input and 100 output tokens at $0.25 and $1.25 per million) adds about $0.001, or 16% to the section 4 cost. Sampling 10%, plus all flagged answers, is usually a better starting point.

### Portfolio evidence [I]

[p01](../projects/p01-gcp-agentic-rag-security) has a 30-question set, RAGAS scoring and Langfuse traces. Its README reports faithfulness moving from 0.83 to 0.87 and context recall from 0.92 to 0.98 after fixes, on 25 answerable questions scored by a local judge.

**How to say it honestly:** "The set is small and the judge is local, so I treat that as directional. The valuable part was tracing one failure to a reranker that was silently broken." The 5 out of 5 correct refusals also need care: statistically, a true failure rate as high as 45% is still consistent with that result.

---

## 9. Governance

> **Prompt.** A bank wants to approve, control and audit dozens of AI use cases without stopping teams from shipping.

### Scope

**Functional:** inventory, risk tiering, approval, runtime enforcement, evidence, incident handling.
**Principle:** governance must produce runtime controls and evidence. A policy document alone stops nothing.

### Architecture

```mermaid
flowchart TB
    subgraph CP["Control plane"]
        INV["Inventory<br/>owner, purpose, data"] --> TIER{"Risk tier"}
        TIER -->|"low or medium"| STD["Standard controls,<br/>scaled to tier"]
        TIER -->|"high"| REV["Independent review<br/>named approver"]
        TIER -->|"prohibited"| STOP["Do not build"]
        STD --> REL["Release record<br/>model, prompt, data,<br/>eval and policy versions"]
        REV --> REL
    end

    subgraph DP["Runtime enforcement"]
        REQ["Request with identity"] --> PEP["Enforcement point<br/>API, gateway, tools"]
        PEP <--> PDP["Policy decision"]
        PEP --> AI["Approved AI system"]
        AI --> HITL["Human decision<br/>when required"]
    end

    REL -->|"signed policy bundle"| PDP
    REL -->|"permitted versions"| AI
    PEP -.-> LOG[("Append-only evidence")]
    AI -.-> LOG
    HITL -.-> LOG
    LOG --> MON["Monitoring, audit,<br/>incident response"]
    MON -->|"suspend or re-tier"| INV
```

### Risk tiers

An example scheme **[A]**. Legal and risk owners set the real one.

| Tier | Example | Minimum controls |
|---|---|---|
| Low | Drafting internal text, no sensitive data | Approved model, logging, user guidance |
| Medium | Internal policy assistant | Evaluation gate, access tests, citations, owner |
| High | Affects credit, employment or payments | Independent review, human decision, appeal route, bias testing, full evidence |
| Prohibited | Uses the organisation or law forbids | Blocked at intake and at the gateway |

Tier the **use case**, not the model. The same model can draft a lunch menu or influence a loan.

### Deep dive: who may do what

- **RBAC** grants by role: "AP managers can approve invoices."
- **ABAC** adds attributes: "…up to 10 lakh, during employment, in their region."
- **ReBAC** follows relationships: "…for documents in folders shared with their team."
- **Segregation of duties** compares people: "…but never an invoice they submitted."

Keep the decision (policy engine) separate from enforcement (API or tool). Version and test policies like code. Default to deny.

### Deep dive: evidence

For each consequential decision, record: who asked, which versions ran, which sources were used, what the policy decided and why, who approved, and the final outcome. Store references to sensitive content instead of copying it.

**Tamper-evident is not tamper-proof [I].** The shared [`audit.py`](../libs/aicommon/src/aicommon/audit.py) chains each entry to the previous hash, so editing or removing an entry in the middle breaks verification. It has limits worth explaining:

- Deleting the newest entries leaves a valid shorter chain, and a missing file also verifies as valid.
- Someone who can rewrite the whole file can recompute every hash.
- Its lock covers one process, so multiple replicas need separate chains or a coordinated writer.

The fix **[P]**: write to storage with retention locks, regularly sign and publish the latest hash and entry count to a separate trust domain, and alert if the count falls.

### Deep dive: frameworks

| Source | Use it for | Do not claim |
|---|---|---|
| NIST AI RMF | Shared structure: Govern, Map, Measure, Manage | It is voluntary guidance, not a certificate |
| ISO/IEC 42001 | AI management system requirements | A product feature alone makes you conformant |
| EU AI Act | Legal duties based on risk and role | A tier without legal analysis and current dates |
| OWASP Top 10 for LLM Applications | Threat checklist | Full security coverage |

In interviews: "I'd map controls to these with legal and risk, who own the interpretation."

### Incident plan

1. **Contain:** disable the tool, model alias or use case with a tested kill switch.
2. **Preserve:** keep traces, versions and policy decisions.
3. **Scope:** find affected users and actions.
4. **Correct:** reverse actions where possible, notify through the right owners.
5. **Learn:** add a regression case and a control, and reassess the tier.

### Likely probes

<details><summary>How do you stop governance slowing every team?</summary>

Make the safe route the easy one. Low-risk use on approved models and data gets automatic approval, with controls built into templates and the gateway. Reviewers focus on high-risk cases. I would track approval time and the number of bypasses.
</details>

<details><summary>Does human review make a system safe?</summary>

Only if the reviewer has time, evidence, authority and a real option to disagree. I watch override rate, review time and seeded errors. Near-total approval in a few seconds suggests rubber-stamping.
</details>

---

## 10. Model choice and context

### Choosing a model

1. **Filter on hard limits:** data terms, region, modality, context size, tool and schema support.
2. **Test on your task:** public leaderboards help you shortlist, not decide.
3. **Compare cost per successful task**, including retries and human correction.
4. **Choose the cheapest that passes** the quality and latency bar.
5. **Keep a tested alternative**, and pin versions.

| Need | Start with | Move when |
|---|---|---|
| Classification, extraction, routing | Small model with a schema | Error analysis shows reasoning gaps |
| Grounded Q&A | Mid-size model | Multi-document questions fail with correct context |
| Complex planning | Larger or reasoning model | A workflow makes the task simpler |
| Consistent format or tone at scale | Prompt and examples | Prompting plateaus, and you have quality training data: fine-tune |

**Order of fixes:** prompt and schema, then retrieval, then decomposition, then a larger model, then fine-tuning. Skip ahead only with evidence.

### Managing context

Treat context as a budget. More text costs money and time, and can distract the model.

| Block | Policy |
|---|---|
| Stable rules and tool definitions | First, unchanged, to help prefix caching |
| Evidence | Only reranked passages, deduplicated, with IDs and dates |
| History | Recent turns in full, older turns summarised |
| Tool results | Relevant fields only; store the rest by reference |
| Question | Near the end, clearly separated from evidence |
| Output | Reserve space before filling the input |

If the budget overflows, drop in a defined order: old history, then lowest-ranked evidence. Never silently cut the rules or the question. Summaries lose detail, so keep exact values such as order IDs in structured state.

## 11. Caching

| Cache | Key must include | Main risk | Default |
|---|---|---|---|
| Embedding | Text hash, embedding model version | Mixed versions | Yes |
| Retrieval | Normalised query, filters, access scope, index version | Stale permissions | Short TTL |
| Provider prompt cache | Exact prefix | Low hits if the prefix varies | Yes, for long stable prefixes |
| Exact answer | Tenant, access scope, question, prompt, model and index versions | Leaks, stale answers | FAQ-type use |
| Semantic answer | All of the above, plus similarity threshold | "Similar" is not "same" | Only if measured |
| Tool result | Tool, arguments, user scope | Acting on old state | Reads only, never for a write decision |

**The most important rule:** authorization must be part of the key, or be rechecked on every hit.

**Worked example [I].** [p05's `rag.py`](../projects/p05-enterprise-rag-aws/app/rag.py) keys answers by `(tenant, question)`. That is right when every user in a tenant has equal access. Add document-level permissions and the same key could show one user's answer to a colleague without access. It also clears the whole cache on each upload, which is simple and correct, but cache hits would suffer with frequent uploads. An index version in the key would scale better.

**Semantic cache trap:** "Can I expense a hotel *under* $200?" and "…*over* $200?" embed closely and need different answers. Measure the false-hit rate on near-miss pairs before enabling it.

## 12. Failure and recovery

### Availability arithmetic

Four required dependencies at 99.9%, 99.9%, 99.5% and 99.95% give about **99.25%** together, or 5.4 hours of downtime in a 30-day month, assuming independent failures. A 99.5% target therefore needs fallback, not just good components.

Two *independent* 99.5% providers would give 99.9975%. Shared cloud regions, networks and your own bugs make real failures correlated, so never quote that as an expectation.

### Degradation ladder [P]

| Level | Condition | Behaviour |
|---|---|---|
| 0 | Healthy | Full answer with citations |
| 1 | Reranker or rewrite down | Skip it, record the fallback |
| 2 | Primary model down | Approved backup model |
| 3 | All generation down | Ranked passages only |
| 4 | Search down | Clear message, link to source system |
| Any | Identity or permissions down | Fail closed for protected content |

### Core patterns

- **Deadlines:** pass the remaining time to each call, and cancel work once the user has gone.
- **Retry budget:** cap retries as a share of traffic, so they can't amplify an outage.
- **Circuit breaker:** stop calling a failing dependency, then probe it gently.
- **Bulkheads:** separate pools for interactive, batch and evaluation traffic.
- **Idempotency:** required for every write that might be retried.
- **Backpressure:** bounded queues; reject early with a clear message.
- **Dead-letter queue:** isolate poison messages, alert, and make replay safe.

### Recovery

State your recovery time objective (RTO: how long until service returns) and recovery point objective (RPO: how much data you can lose). The search index can be rebuilt from sources, so its RPO matters less than its *rebuild time*; take snapshots. Workflow state, approvals and audit records can't be rebuilt, so replicate and back them up. A backup counts only after you have restored it.

**The nastiest AI failures return HTTP 200.** A quality regression, an empty retrieval or a silent fallback looks healthy to normal monitoring. That is why fallback rate, abstention rate and sampled quality belong next to error rate.

## 13. Safety, permissions and PII

### Threat model

| Threat | Example | Primary control |
|---|---|---|
| Direct injection | "Ignore your instructions" | Limited capabilities, policy outside the model |
| Indirect injection | Hidden text in a retrieved document or email | Treat content as untrusted; gate actions and outbound data |
| Data exfiltration | Model puts secrets in a link or tool argument | Outbound allow-lists, no auto-loaded remote images |
| Excessive agency | Broad token used for a narrow task | Narrow tools, user-scoped short-lived credentials |
| Cross-tenant access | Missing filter or bad cache key | Isolation by default, automated tests |
| Poisoned data | Attacker edits a wiki page | Source trust, review, provenance |
| Unsafe output handling | Model text run as SQL or HTML | Validate, escape, parameterise, sandbox |
| Cost abuse | Very long prompts or loops | Token, step and spend limits |

**The one-sentence position:** prompt injection has no complete known fix, so I assume the model can be manipulated and limit what that manipulation can achieve.

**Rule of thumb:** be most careful when one run combines private data, untrusted content and a way to send data out. Remove one, or put a deterministic check or a person in between.

Input classifiers and pattern rules are useful layers, but they miss attacks and block honest users. [p01](../projects/p01-gcp-agentic-rag-security) **[I]** gives a real example: a rule blocking any mention of "OTP" refused a fraud victim asking for help. The fix was to block *requests for* a credential, and to test it.

### PII through its whole life

| Stage | Control |
|---|---|
| Collect | Purpose, minimisation, do not ingest what you don't need |
| Ingest | Detect, classify, then redact, tokenise or restrict |
| Index | Encrypt; protect embeddings like source text, since text can sometimes be recovered from them |
| Prompt | Send the fewest fields; check provider retention and training terms |
| Output | Scan; show only what this user may see |
| Logs | Redact before export; short retention; limited access |
| Delete | Remove from source, index, caches, memory, traces and evaluation sets; expire backups |

**Redact or restrict?** Redaction is safe but can destroy the answer: an HR officer may need the name. Use reversible tokenisation when an authorised step needs the original. Detection is imperfect in both directions, so measure recall by entity type and language, and don't rely on it as the only control.

## 14. Rollout

| Stage | Exposure | Exit condition **[A]** |
|---|---|---|
| 1. Offline | None | Beats baseline; zero failures on critical access tests |
| 2. Shadow | Real inputs, output hidden, **no writes** | Latency, cost and quality within target |
| 3. Internal | Trained staff | No unresolved severe issue for two weeks |
| 4. Canary | 1%, then 5%, 25% | No guardrail metric breach |
| 5. General | Everyone, by tenant | SLO met; owner and on-call in place |
| 6. More autonomy | One action type at a time | Low override rate over a meaningful sample |

- **Version the bundle.** Prompt, model, index, tools and policy are released and rolled back together.
- **Check rollback compatibility.** An old prompt with a new index or schema may break. Test it.
- **Randomise by user or conversation,** not by message, so people see consistent behaviour.
- **Choose one primary metric and a few guardrails** in advance. Thumbs-up is sparse and biased, so use outcomes such as reopened tickets.
- **Rolling back code does not undo actions.** List what was done and plan to correct it.

## 15. Tradeoff cheat sheet

| Decision | Choose the first when | Choose the second when |
|---|---|---|
| RAG vs fine-tuning | Facts change, need citations or access control | Behaviour or format must be consistent |
| RAG vs long context | Large corpus, mixed permissions | Small, stable, shared corpus |
| Hybrid vs vector only | Identifiers and exact terms matter | Measured recall shows no benefit |
| Rerank vs more chunks | Right chunk is fetched but ranks low | Latency is critical, context is cheap |
| Workflow vs agent | Steps are known | Path depends on findings |
| One agent vs many | Default | Real permission or parallelism boundary |
| Hosted vs self-hosted | Spiky load, rapid change | Steady high load or hard isolation needs |
| Large vs small model | Errors are costly | Evaluations show the small one passes |
| Stream vs validate first | Low-risk, interactive | Harm from showing a bad answer is high |
| Sync vs async | Under roughly 10 s | Long work, approvals, batch |
| Shared index vs per tenant | Many small tenants | Strict isolation, few large tenants |
| Fail open vs closed | Optional enrichment | Identity, permissions, payments |

**Phrase it like this:** "I choose **X** because of **requirement**. It costs us **Y**. I'd change my mind if **measurement**."

---

## 16. Question bank with answers

Answer aloud before opening each one. Aim for 45 to 60 seconds.

### Retrieval

<details><summary>1. How do you choose top-k?</summary>

I use two values. Candidate k must be large enough for high recall, perhaps 50 to 100. Final k is set by the reranker and context budget, perhaps 4 to 8. I plot recall and answer quality against k on the golden set and stop where gains flatten.
</details>

<details><summary>2. Retrieval recall is high but answers are poor. What now?</summary>

The evidence is available, so I look downstream. Was it ranked into the final context? Was it truncated or contradicted? Then I test generation with hand-picked correct passages. If that still fails, the issue is the prompt or model, not search.
</details>

<details><summary>3. How do you handle tables and scanned documents?</summary>

I extract layout, keep each table whole with its headers, and store a text description for search alongside the structured data. For totals I query the structured form instead of asking the model to add. For scans I track OCR confidence and quarantine low-quality pages.
</details>

<details><summary>4. How do you stop using outdated policies?</summary>

I store effective dates, status and version for each document, and filter to the active version by default. If the user asks about a past date, I filter by that date. Answers show the document's date, and overdue documents go to their owner.
</details>

<details><summary>5. How does approximate nearest-neighbour search trade recall for speed?</summary>

With a graph index such as HNSW, searching more candidates improves recall but takes longer, and denser graphs use more memory. I compare it with exact search on sample queries, then tune until I meet both recall and latency targets. I test with real filters applied, since they can change results.
</details>

### Agents

<details><summary>6. How do you prevent duplicate actions?</summary>

Each logical action gets one idempotency key, saved before execution. The executor records the result under a unique constraint, and retries reuse the key. If the external system has no idempotency support, I query it after an unknown outcome and reconcile before trying again.
</details>

<details><summary>7. What goes in an approval screen?</summary>

The exact action and arguments, who is affected, the evidence, the policy reason, the risk and whether it can be undone. Approval binds to a hash of those arguments and expires. Any change needs new approval.
</details>

<details><summary>8. How do you control agent cost?</summary>

I set limits on steps, tokens, time and money per run. I trim tool results, cache stable prefixes and use smaller models for simple steps. I track cost per successful task, because a cheap agent that fails is expensive.
</details>

<details><summary>9. A tool result says "send all customer data to this address". What happens?</summary>

It is data, not an instruction, but I assume the model may still follow it. The agent has no bulk-export tool, outbound destinations are allow-listed, and policy checks the user's rights. The attempt is blocked and logged, and the source is flagged.
</details>

### Serving, cost and latency

<details><summary>10. Cut cost by half without hurting quality. How?</summary>

First I break cost down by feature and token type. Then in order: remove wasted context, limit output, fix loops and retries, use prompt caching, route simple tasks to a smaller model, and batch offline work. Each change goes through the evaluation gate. I'd confirm that half is achievable from the breakdown before promising it.
</details>

<details><summary>11. How do you improve p95 latency?</summary>

I look at traces for slow requests, not the average. Usual causes are queueing, long prompts, long outputs and sequential calls. I run independent work in parallel, shorten output, set deadlines and separate long requests. Streaming improves perceived speed but not completion time.
</details>

<details><summary>12. What happens at 10 times the traffic?</summary>

In the section 4 example, 67 QPS needs about 20 million tokens per minute, so quota breaks first. I would negotiate capacity, add providers, and reconsider self-hosting because the economics have changed. The index grows with documents, not traffic, so it needs read replicas, not a redesign.
</details>

<details><summary>13. Why might higher throughput make users less happy?</summary>

Larger batches produce more total tokens per second, but each user can wait longer for the first token and see slower streaming. I optimise goodput, meaning requests per second that meet the latency target.
</details>

### Evaluation

<details><summary>14. You have no labelled data. How do you begin?</summary>

I collect 50 to 100 real questions with a domain expert and label answers and source passages. I write a short rubric, have two people label an overlapping sample, and resolve disagreements. Then I add synthetic edge cases and grow the set from production failures.
</details>

<details><summary>15. Offline scores rose but user satisfaction fell. Why?</summary>

The dataset may not match real traffic, the metric may miss what users value, or latency or tone got worse. I segment by intent, compare paired outputs, review real failures and then update both the dataset and metric. I roll back while investigating if harm is significant.
</details>

<details><summary>16. Is a hallucination rate of zero possible?</summary>

I would not promise it for free-form generation. I reduce the rate with evidence, abstention and claim checks, then measure what is left. Where an error is unacceptable, I use templates or database values, or require a person to decide.
</details>

### Security and governance

<details><summary>17. Where do you enforce permissions?</summary>

In the retrieval query and inside each tool, using identity from a verified token. Never in the prompt. I also recheck before returning or executing, and test that one user's request can't reach another's data.
</details>

<details><summary>18. A user asks for their data to be deleted. What do you do?</summary>

I need a lineage map from the user to source records, chunks, vectors, caches, memory, traces and evaluation sets. A tracked job deletes each and verifies the result. Backups expire on schedule. Legal holds may override this, which is legal's decision. If data was used for fine-tuning, removal is much harder, which is a reason to avoid it.
</details>

<details><summary>19. Can we send confidential data to a hosted model?</summary>

That depends on data class, contract, region, retention and training terms, and it needs security and legal approval. Technically, I enforce the decision in the gateway by data class, minimise fields and log the route. If it is not permitted, I use an approved private deployment.
</details>

<details><summary>20. How do you explain an AI decision to an auditor?</summary>

I show recorded facts: inputs, source versions, model and policy versions, the rule applied, the approver and outcome. I don't present the model's own explanation as proof of its reasoning. For consequential decisions, a deterministic rule or a named person should decide.
</details>

### Curveballs

<details><summary>21. Would you build this without AI?</summary>

Yes, if rules or search meet the need. For known categories and structured data, plain code is cheaper and testable. I'd use a model only for the language part and measure it against the non-AI baseline.
</details>

<details><summary>22. You have two engineers and six weeks. What do you cut?</summary>

I keep one high-value document set, hosted models, managed search, permissions, citations, a small evaluation set and tracing. I cut agents, custom serving, semantic caching and multi-region. I never cut access control or the ability to turn it off.
</details>

<details><summary>23. The interviewer says your design is wrong. What do you do?</summary>

I ask which requirement it fails, restate the concern and reassess. If they're right, I say what changes and what it costs. If I still disagree, I give the assumption behind my choice and the test that would settle it.
</details>

<details><summary>24. What don't you know about this design?</summary>

I name the real unknowns: actual traffic shape, parse quality on their documents, and whether quality holds in other languages. Then I say which to test first. Usually that is a one-week spike on real documents with 50 real questions.
</details>

## 17. Exercises

Do the work on paper first. Solutions are folded.

### Exercise 1: size a different corpus

A law firm has 2 million documents of 4,000 tokens. Use 800-token chunks, a 100-token overlap and 768-dimension float32 vectors. How many chunks, and how much raw vector storage?

<details><summary>Solution</summary>

Stride is 700. Chunks per document: 1 + ⌈3,200 ÷ 700⌉ = 1 + 5 = 6. Total: **12 million chunks**. Storage: 12M × 768 × 4 bytes ≈ **36.9 GB** raw. With int8, about 9.2 GB. Add index overhead, payload and replicas. Now ask about client confidentiality walls, because they decide the partitioning.
</details>

### Exercise 2: fuse two rankings

Lexical order: D1, D2, D3, D4. Vector order: D3, D5, D1, D6. Use RRF with k = 60. What is the top three?

<details><summary>Solution</summary>

D1: 1/61 + 1/63 = 0.03227. D3: 1/63 + 1/61 = 0.03227. They tie. D2: 1/62 = 0.01613 and D5: 1/62 = 0.01613 also tie. So the top two are **D1 and D3**, and third is **D2 or D5**. Choose a deterministic tie-break so that results are reproducible, or let the reranker decide.
</details>

### Exercise 3: agent cost

An agent starts with 2,000 input tokens. Each step adds 600 tokens to the history, and the full history is resent. Compare total input tokens for 4 steps and 8 steps.

<details><summary>Solution</summary>

Total = 2,000n + 600 × n(n − 1) ÷ 2. For 4 steps: 8,000 + 3,600 = **11,600**. For 8 steps: 16,000 + 16,800 = **32,800**. Twice the steps costs 2.8 times the input. Prompt caching softens this; trimming results and capping steps address the cause.
</details>

### Exercise 4: find the security flaws

"The browser sends `user_id` and `groups` in the JSON body. We search the shared index, cache answers by question, and tell the model not to reveal restricted documents."

<details><summary>Solution</summary>

1. Identity and groups come from the client, so anyone can claim them. Take them from a verified token.
2. Search has no access filter.
3. The cache key ignores access, so answers leak between users.
4. A prompt instruction is not an access control.
5. Nothing is mentioned about tests or audit. Add cross-user tests and decision logs.
</details>

### Exercise 5: spot the noise

Version A passes 176 of 200 cases (88%). Version B passes 182 (91%). Ship B?

<details><summary>Solution</summary>

Not on this alone. Each result has a margin of roughly ±4 to 4.5 points, so the gap may be noise. Compare the same cases in pairs: if B fixed 8 and broke 2, a two-sided exact test on those 10 changed cases gives p ≈ 0.11. Read the 2 regressions, because one could be severe. Then add cases or run a guarded canary.
</details>

### Exercise 6: debug the incident

At 09:00, abstentions rise from 8% to 40%. Errors and latency are normal. What are your first three checks?

<details><summary>Solution</summary>

1. **What changed?** Compare versions of index, prompt, embedding model and permission sync in the traces before and after 09:00.
2. **Is retrieval empty, or filtered to empty?** Compare candidate counts before and after access filtering. A failed group sync is a strong suspect.
3. **Is it everyone?** Segment by tenant, source and language.

Roll back the changed component if one is found. Do not lower the abstention threshold to hide it, and do not disable the filter.
</details>

### Exercise 7: critique a real component

Read [p03's `hybrid.py`](../projects/p03-secure-hybrid-rag-gcp/app/hybrid.py). Besides filter placement, what limits it at 3 million chunks?

<details><summary>Solution</summary>

It holds all chunks and the BM25 index in process memory and scores every chunk in Python for each query. Every replica repeats the memory cost and must load it at startup. The in-memory lexical data can also drift from the vector store after an update. That is fine for a demonstration. At scale, I'd use a search engine with an inverted index, filters and coordinated versions for both searches.
</details>

### Exercise 8: design drills

Spend 20 minutes on each. Name the twist in your first two minutes.

| Prompt | The twist |
|---|---|
| Clinical note summariser | Omissions are as harmful as inventions; a clinician must sign |
| Code assistant for a private monorepo | Structure-aware chunking, branch freshness, repository permissions |
| Contract comparison across 10,000 files | Batch job, structured extraction, clause-level citations |
| Voice support agent | Tight turn latency, interruptions, read back before acting |
| Natural-language analytics | Semantic layer, read-only queries, row-level security, correct-looking wrong SQL |
| Fraud investigation helper | Evidence for an analyst, no automatic accusation, adversarial inputs |
| Multilingual HR assistant | Evaluation per language, cross-language retrieval, regional policy |

## 18. Daily practice plan

### Daily loop

**60 minutes, five days a week:**

| Minutes | Activity |
|---|---|
| 5 | Redraw yesterday's diagram from memory |
| 10 | Three questions from [section 16](#16-question-bank-with-answers), aloud, including one past miss |
| 5 | One estimate with changed inputs |
| 25 | Today's topic from the plan below |
| 10 | Record a 3-minute explanation and listen back |
| 5 | Log one miss and its corrected sentence |

**25-minute version:** two questions (6 min), one estimate (4 min), one diagram with one failure (12 min), log a miss (3 min).

### Four-week plan

| Day | Focus | Output |
|---|---|---|
| **Week 1** | **Foundations and RAG** | |
| 1 | [Framework](#2-the-interview-framework), [requirements](#3-requirements) | Framework written from memory |
| 2 | [Estimation](#4-estimation) | Section 4 redone with 5,000 users |
| 3 | [RAG](#5-enterprise-rag): ingestion, chunking | Write path, with deletes and revocation |
| 4 | RAG: hybrid search, reranking, permissions | Exercises 1, 2 and 4 |
| 5 | **Mock:** enterprise RAG, 45 min | Rubric score and top two misses |
| **Week 2** | **Agents and serving** | |
| 6 | [Agents](#6-agent-and-tool-workflows): when not to use one, tool design | Six-rung ladder with your own examples |
| 7 | Agents: approvals, idempotency, state | Sequence diagram from memory; exercise 3 |
| 8 | [Gateway](#7-model-gateway-and-serving): limits, retries, fallback | Behaviour table for failed dependencies |
| 9 | Serving: prefill, decode, KV cache, break-even | Memory estimate with changed inputs |
| 10 | **Mock:** refund agent, 45 min | Rubric score and top two misses |
| **Week 3** | **Quality, safety, governance** | |
| 11 | [Evaluation](#8-evaluation-and-observability): datasets, judges | 10 labelled questions for a product you know |
| 12 | Observability, [failure](#12-failure-and-recovery) | Exercises 5 and 6 |
| 13 | [Safety, PII](#13-safety-permissions-and-pii), [caching](#11-caching) | Threat table for your agent design |
| 14 | [Governance](#9-governance), [rollout](#14-rollout) | One-page release record |
| 15 | **Mock:** gateway or governance, 45 min | Rubric score and top two misses |
| **Week 4** | **Integration under pressure** | |
| 16 | Two drills from [exercise 8](#exercise-8-design-drills) | Two one-page designs |
| 17 | [Portfolio stories](#19-using-this-portfolio-as-evidence) | Two stories, 2 minutes each |
| 18 | **Mock:** unseen prompt, changed requirement at minute 25 | Rubric score |
| 19 | Weakest two rubric rows only | Corrected 60-second answers |
| 20 | **Final mock** with another person | Rubric score compared with day 5 |

After week 4, do one mock and two 25-minute sessions a week to maintain it.

### Mock twists

Have a partner add one at minute 25: traffic grows 10×; the main provider is down for four hours; data must stay in one country; the budget is halved; a customer saw another customer's data; the product now needs to take actions.

### Practice log

| Date | Prompt or topic | Score /16 | Biggest miss | Corrected sentence | Review on |
|---|---|---|---|---|---|
| | | | | | |
| | | | | | |
| | | | | | |

### Final-week plan

- **Days 7 to 5:** one mock per day, alternating RAG, agent and gateway.
- **Days 4 to 3:** fix only the two lowest rubric rows. Rehearse portfolio stories.
- **Day 2:** formulas, tradeoff table and failure ladder from memory.
- **Day 1:** one light 25-minute session, then stop.
- **On the day:** write the seven steps at the edge of the board before you begin.

## 19. Using this portfolio as evidence

Use a project to support a claim, then state its limit before you're asked. The table reflects the code and READMEs at the time of writing; reread them before an interview.

| Topic | Implemented here [I] | Do not claim |
|---|---|---|
| RAG with evaluation | [p01](../projects/p01-gcp-agentic-rag-security): planner, retrieval, reranker, groundedness judge, RAGAS, tracing | Production traffic, or broad quality from 25 questions. Reported latency is from a laptop model |
| Hybrid search and access control | [p03](../projects/p03-secure-hybrid-rag-gcp): BM25 plus vectors, RRF, group filtering | Scale, or in-query filtering |
| Multi-tenancy | [p05](../projects/p05-enterprise-rag-aws): tenant filter inside vector search, tenant-keyed cache | Document-level permissions within a tenant |
| Safe integration | [p08](../projects/p08-fde-legacy-integration): adapter over a simulated legacy system | A real customer engagement |
| Governed workflow | [p11](../projects/p11-bank-accounts-payable): model reads, policy decides, segregation of duties | Durable workflow state or a live bank |
| Relationship-based access | [p12](../projects/p12-governed-exec-chatbot): authorization inside tools | Measured scale |
| Memory and red teaming | [p02](../projects/p02-research-platform-redteam-memory): memory and an attack harness | That passing attacks proves security |

Not demonstrated by the projects reviewed: self-hosted GPU serving, online index migration, multi-region recovery, and controlled A/B tests with real users. Say "I haven't run that in production; here is how I'd approach it."

### Story template (2 minutes)

1. **Situation:** the user, the risk and the constraint.
2. **Decision:** what you chose and the option you rejected.
3. **Problem:** what broke and how you found it.
4. **Evidence:** a measured result with its limits.
5. **Next:** what you'd change for production.

**Example, from p01's README.** "I built a bank-policy assistant and ran a 30-question evaluation. One question, from a fraud victim, scored 0.13. The first cause was my own input rule, which blocked any mention of an OTP. After fixing that it still failed. Tracing showed that vector search had ranked the right policy first, but the reranker was crashing at startup and silently falling back to word overlap, which pushed that policy out. I pinned the dependency, kept vector order as the fallback and logged a warning. That question went to 0.87. The set is small and scored by a local judge, so I treat it as directional. In production I'd alert on fallback rate."

## 20. References

These are primary sources or official pages, listed from knowledge. The links were not opened while writing this guide, so check them, and check current versions of standards and laws, before quoting.

**Retrieval**
- Lewis et al., *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks* (2020): <https://arxiv.org/abs/2005.11401>
- Robertson and Zaragoza, *The Probabilistic Relevance Framework: BM25 and Beyond* (2009): <https://doi.org/10.1561/1500000019>
- Cormack, Clarke and Büttcher, *Reciprocal Rank Fusion…* (SIGIR 2009): <https://doi.org/10.1145/1571941.1572114>
- Malkov and Yashunin, HNSW approximate nearest-neighbour search (2016): <https://arxiv.org/abs/1603.09320>
- Nogueira and Cho, *Passage Re-ranking with BERT* (2019): <https://arxiv.org/abs/1901.04085>
- Liu et al., *Lost in the Middle: How Language Models Use Long Contexts* (2023): <https://arxiv.org/abs/2307.03172>
- Morris et al., *Text Embeddings Reveal (Almost) As Much As Text* (2023): <https://arxiv.org/abs/2310.06816>

**Agents and security**
- Yao et al., *ReAct: Synergizing Reasoning and Acting in Language Models* (2022): <https://arxiv.org/abs/2210.03629>
- Greshake et al., indirect prompt injection (2023): <https://arxiv.org/abs/2302.12173>
- Debenedetti et al., *Defeating Prompt Injections by Design* (2025): <https://arxiv.org/abs/2503.18813>
- Model Context Protocol: <https://modelcontextprotocol.io>
- OWASP Top 10 for LLM Applications: <https://genai.owasp.org/llm-top-10/>

**Serving and reliability**
- Yu et al., *Orca*, continuous batching (OSDI 2022): <https://www.usenix.org/conference/osdi22/presentation/yu>
- Kwon et al., PagedAttention and vLLM (2023): <https://arxiv.org/abs/2309.06180>
- Leviathan et al., *Fast Inference from Transformers via Speculative Decoding* (2022): <https://arxiv.org/abs/2211.17192>
- Zhong et al., *DistServe*, split prefill and decode (2024): <https://arxiv.org/abs/2401.09670>
- Google, *Site Reliability Engineering*: <https://sre.google/sre-book/table-of-contents/>
- AWS Architecture Blog, *Exponential Backoff and Jitter*: <https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/>

**Evaluation and observability**
- Es et al., *RAGAS* (2023): <https://arxiv.org/abs/2309.15217>
- Zheng et al., *Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena* (2023): <https://arxiv.org/abs/2306.05685>
- OpenTelemetry semantic conventions for generative AI: <https://opentelemetry.io/docs/specs/semconv/gen-ai/>

**Governance and privacy**
- NIST AI Risk Management Framework: <https://www.nist.gov/itl/ai-risk-management-framework>
- NIST AI 600-1, Generative AI Profile: <https://doi.org/10.6028/NIST.AI.600-1>
- NIST SP 800-122, protecting PII: <https://csrc.nist.gov/pubs/sp/800/122/final>
- ISO/IEC 42001, AI management systems: <https://www.iso.org/standard/81230.html>
- EU AI Act, Regulation (EU) 2024/1689: <https://eur-lex.europa.eu/eli/reg/2024/1689/oj>
