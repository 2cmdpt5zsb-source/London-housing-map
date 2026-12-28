#!/bin/bash
# Downloads sports, food and drink, and health places from OpenStreetMap (Overpass API) for London and the commuter belt.
# usage: get_osm.sh <work dir>     writes <work dir>/osm/<group>.json
set -u; mkdir -p "$1/osm"; cd "$1/osm"
BOX="50.7,-1.7,52.45,1.05"
q() { # name, overpass filter lines
  [ -s "$1.json" ] && grep -q '"elements"' "$1.json" && return
  for try in 1 2 3 4; do
    curl -sS -m 600 -o "$1.json" --data-urlencode "data=[out:json][timeout:500];($2);out center tags;" https://overpass-api.de/api/interpreter
    grep -q '"elements"' "$1.json" && { echo "$1 ok $(wc -c < "$1.json")"; return; }
    echo "$1 retry"; sleep 45
  done
}
q health "nwr[amenity~\"^(doctors|pharmacy|dentist)\$\"]($BOX);"
q sport "nwr[leisure~\"^(sports_centre|fitness_centre|golf_course)\$\"]($BOX);nwr[leisure=pitch][sport=tennis]($BOX);nwr[leisure=swimming_pool][access!=private]($BOX);nwr[club=sport]($BOX);"
q food "nwr[amenity~\"^(restaurant|cafe|pub|bar)\$\"]($BOX);"
