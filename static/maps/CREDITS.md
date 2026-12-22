# Local map data

The six city sheets and the place names in `atlas.json` use data from [OpenFreeMap](https://openfreemap.org/), [© OpenMapTiles](https://openmaptiles.org/) and [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The map view carries attribution links. Retain attribution in redistributions.

The source geographic database and the derived point database in `atlas.json` are made available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The full derived point database is included. Each record contains a pixel X, pixel Y and a place label. The six WebP images are rendered maps. Data attribution applies to the geographic data. The food catalogue is supplied separately by the challenge.

The base layer comes from OpenFreeMap's public planet release `20261220_080001_pt`, using zoom 12 OpenMapTiles vector data. Each 2400 × 2400 WebP is centered on the corresponding city centre in `store.py` and spans 2.88 tiles in Web Mercator. The style uses selected roads, green areas, water and waterways. The point table uses available English, Latin or basic Latin-script names for suburbs, quarters, villages, towns, neighbourhoods and hamlets. The client draws the label subset that fits the current viewport.

Menu locations and orders are fictional. An area label is the closest extracted place within 175 map pixels, roughly 1.5 km. It can differ from an administrative boundary or street address. The demo draws a direct line and simulates progress. No routing or live GPS feed is involved.
