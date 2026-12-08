# Product Knowledge Graph as an MCP Server

A small personal project: industrial product knowledge stored as a **knowledge graph** (RDF with a small ontology and rules), offered to AI agents as tools through an **MCP server**.

The aim is simple: an agent should get answers about products that are **correct, sourced and explainable**, and when sources contradict each other it should say so instead of guessing.

## Why I built this

At work I built a RAG search over product datasheets (structured extraction, chunking, embeddings, hybrid keyword and vector search). One problem kept coming up: the same article number sometimes appears with different specifications in different documents. Vector search can find both passages, but it cannot decide that they contradict each other. I could only flag it with heuristics.

This project tries the knowledge-graph way: model the facts explicitly, keep the source of every statement, and let rules detect conflicts and derive answers.

All product data here is made up. Nothing comes from any employer or customer.

## Architecture

```
  AI agent / LLM app (MCP client)
              │  MCP over stdio (JSON-RPC)
              ▼
  ┌───────────────────────────────────┐
  │ MCP server (src/product_kg/server.py)
  │  tools:                           │
  │   • find_products                 │
  │   • get_article                   │
  │   • check_article_conflicts       │
  │   • check_compatibility           │
  └───────────────┬───────────────────┘
                  ▼
  ┌───────────────────────────────────┐
  │ Knowledge layer (graph.py)        │
  │  rdflib graph + SPARQL queries    │
  │  rules: conflict, compatibility   │
  └───────────────┬───────────────────┘
                  ▼
  data/ontology.ttl  (classes, properties, hierarchy)
  data/products.ttl  (products, variant records, sources, machines)
```

The MCP server only adapts the knowledge layer to the protocol. All logic sits in `graph.py`, so it can be tested without MCP.

Every tool returns a typed Pydantic model, so `tools/list` publishes an **output schema** for each tool and clients can validate the structured result.

## The model (ontology)

| Element | Meaning |
|---|---|
| `Product` > `Pump` > `CentrifugalPump`, `SubmersiblePump`; `Product` > `Motor` | Class hierarchy (`rdfs:subClassOf`) |
| `VariantRecord` | **One statement about one variant from one document**: article number, rated power, voltage, source, page |
| `Datasheet` | The source document |
| `Machine` | Where a product should be installed: supply voltage, max power |

The key design choice is `VariantRecord`. Instead of storing "article X has 4 kW" directly on the product, each statement is its own node with its source. That makes provenance and conflict detection possible.

## Tools

| Tool | What it does | Reasoning used |
|---|---|---|
| `find_products(category)` | Products of a category, including subcategories. Asking for `Pump` also returns centrifugal and submersible pumps. | Class hierarchy via `rdfs:subClassOf*` |
| `get_article(article_number)` | All statements about an article, each with source and page. | Lookup with provenance |
| `check_article_conflicts(article_number?)` | Article numbers with different specs in different sources. | Rule: one article number = one specification |
| `check_compatibility(article_number, machine_id)` | Does the article fit the machine? Returns the rule and the evidence. If sources disagree on the outcome, the answer is `unclear_conflicting_sources`. | Rule: voltage matches and power ≤ machine limit |

Example: `AL-300-04` is listed with 4.0 kW in the 2024 catalogue and 5.5 kW in the 2025 update. For a machine with a 5.0 kW limit, one source says it fits and the other says it doesn't, so the server returns "unclear" with both pieces of evidence instead of picking one.

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev]"

pytest                            # 10 tests for the queries and rules
python scripts/demo_client.py     # starts the server and calls every tool like an agent would
```

To use it from an MCP-capable desktop client, register the command `python -m product_kg.server` (stdio).

## What I learned

- **RAG and knowledge graphs solve different problems.** Vectors are good at finding relevant text. A graph with rules is good at checking facts, combining them and explaining the result.
- **Provenance has to be designed in.** It only works because every statement is its own record with a source.
- **"I don't know" is a valid answer.** Returning "unclear" with evidence is better than a confident wrong answer.
- **MCP keeps the agent side simple.** The agent sees four well-described tools; it doesn't need to know RDF or SPARQL.

## Limits and next steps

- The rules are written in Python + SPARQL. A dedicated rule-based reasoner would let the rules live in the knowledge model itself and be explained automatically.
- Data is hand-written Turtle. A real setup would extract it from datasheets (for example with an LLM) and validate it against the ontology (SHACL) before loading.
- Next: a Java/Spring Boot version using Spring AI's MCP server support, and SHACL validation.

## How it was built

Initially experimented locally in October. Built in December 2026 as a personal learning project, with help from an AI assistant. I reviewed every file and can explain the design choices.
