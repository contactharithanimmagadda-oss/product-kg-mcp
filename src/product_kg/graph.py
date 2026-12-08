"""Knowledge graph logic: load the RDF data, query it with SPARQL, apply rules.

Kept separate from the MCP server so it can be tested without MCP.
"""

from __future__ import annotations

from pathlib import Path

from rdflib import Graph, Namespace

PK = Namespace("http://example.org/productkg#")
DATA_DIR = Path(__file__).resolve().parents[2] / "data"

PREFIXES = """
PREFIX pk:   <http://example.org/productkg#>
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""


def load_graph(data_dir: Path = DATA_DIR) -> Graph:
    """Load the ontology and the instance data into one graph."""
    g = Graph()
    for name in ("ontology.ttl", "products.ttl"):
        g.parse(data_dir / name, format="turtle")
    return g


class ProductKnowledge:
    """Read-only access to the product knowledge graph."""

    def __init__(self, graph: Graph | None = None) -> None:
        self.g = graph if graph is not None else load_graph()

    def _query(self, sparql: str, **bindings):
        return self.g.query(PREFIXES + sparql, initBindings=bindings)

    # ------------------------------------------------------------------
    # 1. Search with class hierarchy (simple RDFS-style reasoning)
    # ------------------------------------------------------------------
    def find_products(self, category: str = "Product") -> list[dict]:
        """Products of a category, including all subcategories.

        `rdfs:subClassOf*` follows the hierarchy, so asking for "Pump"
        also returns centrifugal and submersible pumps.
        """
        rows = self._query(
            """
            SELECT ?product ?label ?typeLabel WHERE {
                ?type rdfs:subClassOf* ?category .
                ?product a ?type ; rdfs:label ?label .
                ?type rdfs:label ?typeLabel .
            } ORDER BY ?label
            """,
            category=PK[category],
        )
        return [
            {"id": str(r.product).split("#")[1], "name": str(r.label), "type": str(r.typeLabel)}
            for r in rows
        ]

    # ------------------------------------------------------------------
    # 2. Lookup with provenance
    # ------------------------------------------------------------------
    def get_article(self, article_number: str) -> list[dict]:
        """All statements about one article number, each with its source."""
        rows = self._query(
            """
            SELECT ?productLabel ?power ?voltage ?sourceLabel ?page WHERE {
                ?rec a pk:VariantRecord ;
                     pk:articleNumber ?art ;
                     pk:ofProduct ?product ;
                     pk:ratedPowerKW ?power ;
                     pk:voltageV ?voltage ;
                     pk:source ?src ;
                     pk:page ?page .
                ?product rdfs:label ?productLabel .
                ?src rdfs:label ?sourceLabel .
                FILTER (STR(?art) = ?article)
            } ORDER BY ?sourceLabel
            """,
            article=_lit(article_number),
        )
        return [
            {
                "product": str(r.productLabel),
                "rated_power_kw": float(r.power),
                "voltage_v": int(r.voltage),
                "source": str(r.sourceLabel),
                "page": int(r.page),
            }
            for r in rows
        ]

    # ------------------------------------------------------------------
    # 3. Rule: one article number must not have different specifications
    # ------------------------------------------------------------------
    def find_conflicts(self, article_number: str | None = None) -> list[dict]:
        """Article numbers that appear with different specs in different records."""
        rows = self._query(
            """
            SELECT ?art ?p1 ?v1 ?s1 ?pg1 ?p2 ?v2 ?s2 ?pg2 WHERE {
                ?r1 a pk:VariantRecord ; pk:articleNumber ?art ;
                    pk:ratedPowerKW ?p1 ; pk:voltageV ?v1 ;
                    pk:source/rdfs:label ?s1 ; pk:page ?pg1 .
                ?r2 a pk:VariantRecord ; pk:articleNumber ?art ;
                    pk:ratedPowerKW ?p2 ; pk:voltageV ?v2 ;
                    pk:source/rdfs:label ?s2 ; pk:page ?pg2 .
                FILTER (STR(?r1) < STR(?r2))
                FILTER (?p1 != ?p2 || ?v1 != ?v2)
            } ORDER BY ?art
            """
        )
        conflicts = []
        for r in rows:
            if article_number and str(r.art) != article_number:
                continue
            conflicts.append(
                {
                    "article_number": str(r.art),
                    "rule": "An article number must have exactly one specification.",
                    "statement_a": {
                        "rated_power_kw": float(r.p1), "voltage_v": int(r.v1),
                        "source": str(r.s1), "page": int(r.pg1),
                    },
                    "statement_b": {
                        "rated_power_kw": float(r.p2), "voltage_v": int(r.v2),
                        "source": str(r.s2), "page": int(r.pg2),
                    },
                }
            )
        return conflicts

    # ------------------------------------------------------------------
    # 4. Rule: is an article compatible with a machine? (with explanation)
    # ------------------------------------------------------------------
    def check_compatibility(self, article_number: str, machine_id: str) -> dict:
        """Apply the compatibility rule and explain which facts led to the result.

        Rule: compatible if voltage == machine supply voltage
              AND rated power <= machine max power.
        If the article has conflicting records, the answer is "unclear"
        instead of guessing.
        """
        machine = self._machine(machine_id)
        if machine is None:
            return {"result": "unknown_machine", "machine_id": machine_id}

        statements = self.get_article(article_number)
        if not statements:
            return {"result": "unknown_article", "article_number": article_number}

        rule = (
            "compatible if voltage equals the machine's supply voltage "
            "and rated power is not above the machine's maximum power"
        )
        evaluations = []
        for s in statements:
            voltage_ok = s["voltage_v"] == machine["supply_voltage_v"]
            power_ok = s["rated_power_kw"] <= machine["max_power_kw"]
            evaluations.append({**s, "voltage_ok": voltage_ok, "power_ok": power_ok,
                                "compatible": voltage_ok and power_ok})

        verdicts = {e["compatible"] for e in evaluations}
        if len(verdicts) > 1:
            result = "unclear_conflicting_sources"
        else:
            result = "compatible" if verdicts.pop() else "not_compatible"

        return {
            "result": result,
            "article_number": article_number,
            "machine": machine,
            "rule": rule,
            "evidence": evaluations,
        }

    def _machine(self, machine_id: str) -> dict | None:
        rows = list(
            self._query(
                """
                SELECT ?label ?volt ?maxp WHERE {
                    ?m a pk:Machine ; rdfs:label ?label ;
                       pk:supplyVoltageV ?volt ; pk:maxPowerKW ?maxp .
                }
                """,
                m=PK[machine_id],
            )
        )
        if not rows:
            return None
        r = rows[0]
        return {"id": machine_id, "name": str(r.label),
                "supply_voltage_v": int(r.volt), "max_power_kw": float(r.maxp)}


def _lit(value: str):
    from rdflib import Literal

    return Literal(value)
