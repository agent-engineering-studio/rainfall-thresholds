#!/bin/sh
# Copy Bootstrap Italia (fonts) and Leaflet into static/vendor: the page needs no CDN.
set -eu
cd "$(dirname "$0")"
npm install --no-audit --no-fund --silent
rm -rf static/vendor/bootstrap-italia
mkdir -p static/vendor/bootstrap-italia
cp -R node_modules/bootstrap-italia/dist/css node_modules/bootstrap-italia/dist/fonts static/vendor/bootstrap-italia/
rm -rf static/vendor/leaflet
mkdir -p static/vendor/leaflet
cp node_modules/leaflet/dist/leaflet.js node_modules/leaflet/dist/leaflet.css static/vendor/leaflet/
echo "static/vendor ready: bootstrap-italia, leaflet"
