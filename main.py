from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Query

app = FastAPI(title="Minimal Weather API")

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_CODE_MAP = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


async def get_json(client: httpx.AsyncClient, url: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        response = await client.get(url, params=params)
        response.raise_for_status()
        return response.json()
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="Upstream weather service timed out.") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail="Upstream weather service returned an error.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="Failed to contact upstream weather service.") from exc


@app.get("/weather")
async def get_weather(location: str = Query(..., min_length=1, description="City or place name")) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        geocode_data = await get_json(
            client,
            GEOCODING_URL,
            params={"name": location, "count": 1, "language": "en", "format": "json"},
        )

        results = geocode_data.get("results") or []
        if not results:
            raise HTTPException(status_code=404, detail=f"Location '{location}' not found.")

        place = results[0]
        latitude = place.get("latitude")
        longitude = place.get("longitude")
        if latitude is None or longitude is None:
            raise HTTPException(status_code=502, detail="Geocoding service returned incomplete data.")

        weather_data = await get_json(
            client,
            WEATHER_URL,
            params={"latitude": latitude, "longitude": longitude, "current": "temperature_2m,weather_code,wind_speed_10m"},
        )

        current = weather_data.get("current")
        if not current:
            raise HTTPException(status_code=502, detail="Weather service returned incomplete data.")

        weather_code = current.get("weather_code")
        weather_description = WEATHER_CODE_MAP.get(weather_code, "Unknown weather condition")

        location_name = ", ".join(
            part for part in [place.get("name"), place.get("admin1"), place.get("country")] if part
        )

        return {
            "location": location_name,
            "temperature": current.get("temperature_2m"),
            "weather_description": weather_description,
            "wind_speed": current.get("wind_speed_10m"),
        }
