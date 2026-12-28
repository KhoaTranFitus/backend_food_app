"""Keep the provider credential on the server and require a verified session."""
from urllib.parse import quote

import requests
from flask import jsonify, request

from services.tomtom_service import TOMTOM_API_KEY
from . import map_bp


@map_bp.post("/map/address")
def search_address():
    data = request.get_json(silent=True)
    query = data.get("query") if isinstance(data, dict) else None
    if not isinstance(query, str) or not (1 <= len(query.strip()) <= 150):
        return jsonify(error="Invalid query"), 400
    if not TOMTOM_API_KEY:
        return jsonify(error="Address search unavailable"), 503
    try:
        url = "https://api.tomtom.com/search/2/search/" + quote(query.strip(), safe="") + ".json"
        response = requests.get(url, params={"key": TOMTOM_API_KEY, "limit": 10}, timeout=10)
        response.raise_for_status()
        return jsonify(results=response.json().get("results", []))
    except (requests.RequestException, ValueError):
        return jsonify(error="Address search unavailable"), 502
