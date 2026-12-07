import json
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .services import analyze_routes, geocode_place


@require_GET
def health_check(request):
    return JsonResponse({"status": "ok", "service": "Spotter Weather-Aware Truck Routing API"})


@require_GET
def geocode_view(request):
    query = request.GET.get("q", "")
    try:
        result = geocode_place(query)
        return JsonResponse(result)
    except ValueError as err:
        return JsonResponse({"error": str(err)}, status=400)
    except Exception as err:
        return JsonResponse({"error": f"Geocoding failed: {err}"}, status=502)


@csrf_exempt
@require_POST
def analyze_routes_view(request):
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    origin = body.get("origin", "")
    destination = body.get("destination", "")
    departure_time = body.get("departure_time", "")
    load_weight_lb = float(body.get("load_weight_lb", 25000))
    interval_miles = int(body.get("interval_miles", 25))

    if interval_miles not in (10, 25, 50):
        return JsonResponse({"error": "interval_miles must be 10, 25, or 50."}, status=400)

    try:
        result = analyze_routes(
            origin_query=origin,
            destination_query=destination,
            departure_iso=departure_time,
            load_weight_lb=load_weight_lb,
            interval_miles=interval_miles,
        )
        return JsonResponse(result)
    except ValueError as err:
        return JsonResponse({"error": str(err)}, status=400)
    except Exception as err:
        return JsonResponse({"error": f"Route analysis failed: {err}"}, status=502)
