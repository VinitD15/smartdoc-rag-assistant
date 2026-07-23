from typing import Dict, Any, Optional, List
import json


class ResponseFormatter:

    @staticmethod
    def format_dashboard(data: Dict) -> Dict:
        """Standardize dashboard generator response."""
        return {
            "visualization_type": "dashboard",
            "title": str(data.get("title", "Analytics Dashboard"))[:100],
            "summary": str(data.get("summary", ""))[:300],
            "metrics": ResponseFormatter._validate_metrics(data.get("metrics", [])),
            "bar_chart": data.get("bar_chart"),
            "pie_chart": data.get("pie_chart"),
            "table": data.get("table"),
            "insights": str(data.get("insights", ""))[:500],
            "success": bool(data.get("success", False)),
            "confidence": float(data.get("confidence", 0.5)),
            "generated_at": ResponseFormatter._timestamp(),
        }
    
    @staticmethod
    def format_timeline(data: Dict) -> Dict:
        """Standardize timeline generator response."""
        events = data.get("events", [])
        return {
            "visualization_type": "timeline",
            "title": str(data.get("title", "Timeline"))[:100],
            "events": ResponseFormatter._validate_events(events),
            "insights": str(data.get("insights", ""))[:500],
            "success": bool(data.get("success", False)),
            "confidence": float(data.get("confidence", 0.5)),
            "event_count": len(events),
            "generated_at": ResponseFormatter._timestamp(),
        }
    
    @staticmethod
    def format_flowchart(data: Dict) -> Dict:
        """Standardize flowchart generator response."""
        return {
            "visualization_type": "flowchart",
            "title": str(data.get("title", "Process Flowchart"))[:100],
            "nodes": ResponseFormatter._validate_nodes(data.get("nodes", [])),
            "edges": ResponseFormatter._validate_edges(data.get("edges", [])),
            "groups": data.get("groups", []),
            "canvas_w": int(data.get("canvas_w", 1100)),
            "canvas_h": int(data.get("canvas_h", 600)),
            "success": bool(data.get("success", False)),
            "confidence": float(data.get("confidence", 0.5)),
            "node_count": len(data.get("nodes", [])),
            "generated_at": ResponseFormatter._timestamp(),
        }
    
    @staticmethod
    def format_comparison(data: Dict) -> Dict:
        """Standardize comparison generator response."""
        items = data.get("items", [])
        return {
            "visualization_type": "comparison",
            "title": str(data.get("title", "Comparison"))[:100],
            "items": ResponseFormatter._validate_comparison_items(items),
            "insights": str(data.get("insights", ""))[:500],
            "success": bool(data.get("success", False)),
            "confidence": float(data.get("confidence", 0.5)),
            "item_count": len(items),
            "generated_at": ResponseFormatter._timestamp(),
        }
    
    @staticmethod
    def _validate_metrics(metrics: List[Dict]) -> List[Dict]:
        """Validate and clean metrics."""
        validated = []
        for m in metrics[:20]:  # Limit to 20
            if isinstance(m, dict) and m.get("label"):
                validated.append({
                    "label": str(m.get("label", ""))[:50],
                    "value": str(m.get("value", ""))[:30],
                    "trend": str(m.get("trend", ""))[:30],
                    "trend_dir": str(m.get("trend_dir", "neutral"))[:20],
                    "description": str(m.get("description", ""))[:150],
                    "color": str(m.get("color", "#999999"))[:10],
                })
        return validated
    
    @staticmethod
    def _validate_events(events: List[Dict]) -> List[Dict]:
        """Validate and clean events."""
        validated = []
        for e in events[:30]:  # Limit to 30
            if isinstance(e, dict) and e.get("date") and e.get("label"):
                validated.append({
                    "date": str(e.get("date", ""))[:36],
                    "label": str(e.get("label", ""))[:90],
                    "description": str(e.get("description", ""))[:300],
                })
        return validated
    
    @staticmethod
    def _validate_nodes(nodes: List[Dict]) -> List[Dict]:
        """Validate and clean flowchart nodes."""
        validated = []
        for n in nodes[:35]:  # Limit to 35
            if isinstance(n, dict) and n.get("id") and n.get("label"):
                validated.append({
                    "id": str(n.get("id", ""))[:50],
                    "label": str(n.get("label", ""))[:80],
                    "type": str(n.get("type", "process"))[:20],
                    "description": str(n.get("description", ""))[:150],
                    "x": float(n.get("x", 0)) if n.get("x") else 0,
                    "y": float(n.get("y", 0)) if n.get("y") else 0,
                    "shape": str(n.get("shape", "rect"))[:20],
                    "fill": str(n.get("fill", "#ffffff"))[:10],
                })
        return validated
    
    @staticmethod
    def _validate_edges(edges: List[Dict]) -> List[Dict]:
        """Validate and clean flowchart edges."""
        validated = []
        seen = set()
        for e in edges:
            if isinstance(e, dict) and e.get("from") and e.get("to"):
                edge_key = (str(e.get("from")), str(e.get("to")))
                if edge_key not in seen:
                    validated.append({
                        "from": str(e.get("from", ""))[:50],
                        "to": str(e.get("to", ""))[:50],
                        "label": str(e.get("label", ""))[:50],
                    })
                    seen.add(edge_key)
        return validated[:50]  # Limit to 50 edges
    
    @staticmethod
    def _validate_comparison_items(items: List[Dict]) -> List[Dict]:
        """Validate and clean comparison items."""
        validated = []
        for item in items[:12]:  # Limit to 12 items
            if isinstance(item, dict) and item.get("name"):
                metrics = item.get("metrics", {})
                clean_metrics = {}
                for k, v in metrics.items():
                    if isinstance(v, (int, float)):
                        clean_metrics[str(k)[:40]] = float(v)
                
                validated.append({
                    "name": str(item.get("name", ""))[:64],
                    "description": str(item.get("description", ""))[:200],
                    "metrics": clean_metrics,
                })
        return validated
    
    @staticmethod
    def _timestamp() -> str:
        """Get ISO timestamp."""
        from datetime import datetime
        return datetime.utcnow().isoformat() + "Z"
    
    @staticmethod
    def has_errors(response: Dict) -> bool:
        """Check if response has error indicators."""
        return (not response.get("success") 
                or response.get("confidence", 0) < 0.3 
                or response.get("error"))
