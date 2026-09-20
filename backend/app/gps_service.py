import httpx
async def reverse_geocode(latitude:float,longitude:float)->str|None:
    try:
        async with httpx.AsyncClient(timeout=5,headers={"User-Agent":"PotholeAI-POC/1.0"}) as client:
            response=await client.get("https://nominatim.openstreetmap.org/reverse",params={"lat":latitude,"lon":longitude,"format":"jsonv2"}); response.raise_for_status(); return response.json().get("display_name")
    except (httpx.HTTPError,ValueError): return None
