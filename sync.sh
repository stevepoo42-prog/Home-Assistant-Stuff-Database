#!/bin/sh
# Copy the app into the add-on build folder (Docker can only COPY files inside it).
cd "$(dirname "$0")" && cp ../index.html stuffmon/index.html && echo "copied index.html -> stuffmon/"
