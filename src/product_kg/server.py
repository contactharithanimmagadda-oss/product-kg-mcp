"""MCP server that exposes the product knowledge graph as tools for AI agents.

Run:  python -m product_kg.server   (stdio transport)

Every tool returns a typed Pydantic model. The MCP SDK turns each model into
an output schema (shown in tools/list) and sends the result both as
structured JSON and as text, so clients can validate it.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel

from product_kg.graph import ProductKnowledge

kg = ProductKnowledge()

mcp = MCPServer(
    name="product-knowledge-graph",
    instructions=(
        "Answers questions about industrial products from a knowledge graph. "
        "Every answer includes its source document and page. "
        "If sources contradict each other, report the conflict instead of choosing one."
    ),
)


# --- Output models (become the tools' output schemas) -----------------

class Product(BaseModel):
    id: str
    name: str
    type: str


class Statement(BaseModel):
    """One statement about an article, as written in one source document."""
    product: str
    rated_power_kw: float
    voltage_v: int
    source: str
    page: int


class SourcedSpec(BaseModel):
    rated_power_kw: float
    voltage_v: int
    source: str
    page: int


class Conflict(BaseModel):
    article_number: str
    rule: str
    statement_a: SourcedSpec
    statement_b: SourcedSpec


class Machine(BaseModel):
    id: str
    name: str
    supply_voltage_v: int
    max_power_kw: float


class Evidence(Statement):
    voltage_ok: bool
    power_ok: bool
    compatible: bool


class ProductList(BaseModel):
    category: str
    products: list[Product]


class ArticleInfo(BaseModel):
    article_number: str
    statements: list[Statement]


class ConflictReport(BaseModel):
    conflicts: list[Conflict]


class CompatibilityResult(BaseModel):
    result: str  # compatible | not_compatible | unclear_conflicting_sources | unknown_article | unknown_machine
    article_number: str
    machine_id: str
    machine: Machine | None = None
    rule: str | None = None
    evidence: list[Evidence] = []


# --- Tools ------------------------------------------------------------

@mcp.tool()
def find_products(category: str = "Product") -> ProductList:
    """List products of a category, including subcategories.

    Categories: Product, Pump, CentrifugalPump, SubmersiblePump, Motor.
    """
    return ProductList(category=category, products=kg.find_products(category))


@mcp.tool()
def get_article(article_number: str) -> ArticleInfo:
    """Get the specification of an article number, with source document and page."""
    return ArticleInfo(article_number=article_number, statements=kg.get_article(article_number))


@mcp.tool()
def check_article_conflicts(article_number: str | None = None) -> ConflictReport:
    """Find article numbers that have different specifications in different sources."""
    return ConflictReport(conflicts=kg.find_conflicts(article_number))


@mcp.tool()
def check_compatibility(article_number: str, machine_id: str) -> CompatibilityResult:
    """Check if an article fits a machine (CoolingUnitA, WellStationB, PumpStationC).

    Returns the result, the rule that was applied and the facts used as evidence.
    If the sources disagree, the result is 'unclear_conflicting_sources'.
    """
    res = kg.check_compatibility(article_number, machine_id)
    return CompatibilityResult(
        result=res["result"],
        article_number=article_number,
        machine_id=machine_id,
        machine=res.get("machine"),
        rule=res.get("rule"),
        evidence=res.get("evidence", []),
    )


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
