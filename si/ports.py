"""Bounded export of a verified SI finite relation as RCL data facets."""
import json

from .bridge import require, root


def rcl_projection(relation):
    edges = []
    cursor = relation
    while cursor != "nil":
        require(type(cursor) is list and len(cursor) == 3 and cursor[0] == "cons" and len(edges) < 32,
                "SI_RCL", "Expected a bounded finite relation")
        _, edge, cursor = cursor
        require(type(edge) is list and len(edge) == 3 and edge[0] == "edge"
                and all(type(x) is str and 0 < len(x) <= 128 for x in edge[1:]),
                "SI_RCL", "Invalid SI relation edge")
        edges.append(edge[1:])
    relation_root = root("si-relation-value", relation)
    facets = [("si.root", relation_root), ("si.count", str(len(edges)))]
    for i, (origin, target) in enumerate(edges):
        facets.extend([(f"si.edge{i}.source", origin), (f"si.edge{i}.target", target)])
    source = ["reality SIProjection {"]
    source.extend(f"  facet {name} : Text = {json.dumps(value, ensure_ascii=False)}" for name, value in facets)
    source.append("}")
    return {"source": "\n".join(source) + "\n", "relationRoot": relation_root,
            "expectedTarget": dict(facets), "authority": "NONE"}
