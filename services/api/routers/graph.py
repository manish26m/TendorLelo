"""
Knowledge Graph router — explore relationships between vendors, tenders, and departments.
"""
from fastapi import APIRouter, Depends, Query, HTTPException
from neo4j import GraphDatabase
from config import settings
from auth import get_current_user
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

def get_neo4j():
    driver = GraphDatabase.driver(
        settings.NEO4J_URI, 
        auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD)
    )
    try:
        yield driver
    finally:
        driver.close()


@router.get("/vendor-tender")
async def vendor_tender_graph(
    vendor_id: str,
    limit: int = Query(50),
    driver=Depends(get_neo4j),
    current_user=Depends(get_current_user),
):
    """
    Get graph surrounding a specific vendor (what they bid on, what they won).
    Returns nodes and edges suitable for a React force-directed graph.
    """
    with driver.session() as session:
        result = session.run(
            """
            MATCH (v:Vendor {id: $vid})-[r:BID_FOR|WON]->(t:Tender)
            OPTIONAL MATCH (t)-[:ISSUED_BY]->(d:Department)
            RETURN v, r, t, d LIMIT $limit
            """,
            vid=vendor_id,
            limit=limit,
        )
        
        nodes = {}
        edges = []
        
        for record in result:
            v_node = record["v"]
            r_rel = record["r"]
            t_node = record["t"]
            d_node = record["d"]
            
            # Nodes
            nodes[v_node["id"]] = {"id": v_node["id"], "label": v_node["name"], "group": "vendor"}
            nodes[t_node["id"]] = {"id": t_node["id"], "label": t_node["title"], "group": "tender"}
            
            # Edges
            edges.append({
                "source": v_node["id"], 
                "target": t_node["id"], 
                "type": type(r_rel).__name__
            })
            
            if d_node:
                d_id = f"dept_{d_node['name']}"
                nodes[d_id] = {"id": d_id, "label": d_node["name"], "group": "department"}
                edges.append({
                    "source": t_node["id"], 
                    "target": d_id, 
                    "type": "ISSUED_BY"
                })

        return {"nodes": list(nodes.values()), "edges": edges}


@router.get("/sector-map")
async def sector_map(
    sector: str,
    limit: int = Query(50),
    driver=Depends(get_neo4j),
    current_user=Depends(get_current_user),
):
    """
    Visual map of a sector: Top vendors and top departments connected by tenders.
    """
    with driver.session() as session:
        result = session.run(
            """
            MATCH (v:Vendor)-[:WON]->(t:Tender)-[:BELONGS_TO]->(s:Sector {name: $sector})
            MATCH (t)-[:ISSUED_BY]->(d:Department)
            RETURN v.name as vendor, d.name as department, sum(t.budget_inr) as volume
            ORDER BY volume DESC LIMIT $limit
            """,
            sector=sector,
            limit=limit,
        )
        
        return [dict(r) for r in result]
