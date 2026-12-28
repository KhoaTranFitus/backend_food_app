"""
Route endpoints for map routing operations
"""
from flask import jsonify, request
from routes.map import map_bp
from services.tomtom_service import get_route_coordinates


@map_bp.route("/get-route", methods=["POST"])
def get_route():
    """
    Calculate route between two coordinates
    
    Request Body:
        {
            "start_lat": float - Starting latitude,
            "start_lon": float - Starting longitude,
            "end_lat": float - Ending latitude,
            "end_lon": float - Ending longitude
        }
    
    Response:
        {
            "success": bool,
            "message": str,
            "coordinates": [{"latitude": float, "longitude": float}, ...],
            "total_points": int
        }
    """
    try:
        data = request.get_json() or {}
        
        # 🔍 DEBUG LOG: Log incoming request data
        
        # Validate required parameters
        required_fields = ['start_lat', 'start_lon', 'end_lat', 'end_lon']
        for field in required_fields:
            if field not in data:
                return jsonify({
                    "success": False,
                    "message": f"Missing required field: {field}",
                    "coordinates": [],
                    "total_points": 0
                }), 400
        
        start_lat = data.get('start_lat')
        start_lon = data.get('start_lon')
        end_lat = data.get('end_lat')
        end_lon = data.get('end_lon')
        
        
        # Validate coordinate values
        try:
            start_lat = float(start_lat)
            start_lon = float(start_lon)
            end_lat = float(end_lat)
            end_lon = float(end_lon)
        except (ValueError, TypeError) as e:
            return jsonify({
                "success": False,
                "message": "Invalid coordinate format. Must be floats.",
                "coordinates": [],
                "total_points": 0
            }), 400
        
        # Check if start and end coordinates are the same
        if abs(start_lat - end_lat) < 0.0001 and abs(start_lon - end_lon) < 0.0001:
            return jsonify({
                "success": False,
                "message": "Start and end coordinates are the same",
                "coordinates": [],
                "total_points": 0
            }), 400
        
        
        # Call TomTom service to get route
        coordinates = get_route_coordinates(start_lat, start_lon, end_lat, end_lon)
        
        if not coordinates:
            return jsonify({
                "success": False,
                "message": "Could not calculate route",
                "coordinates": [],
                "total_points": 0
            }), 400
        
        return jsonify({
            "success": True,
            "message": f"Route calculated with {len(coordinates)} points",
            "coordinates": coordinates,
            "total_points": len(coordinates)
        }), 200
        
    except Exception as e:
        return jsonify({
            "success": False,
            "message": "Route unavailable",
            "coordinates": [],
            "total_points": 0
        }), 500
