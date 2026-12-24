#!/usr/bin/env bash
# Compile paper/main.tex -> paper/main.pdf using tectonic (preferred) or pdflatex + bibtex.
set -euo pipefail
cd "$(dirname "$0")"

if command -v tectonic >/dev/null 2>&1; then
  tectonic -X compile main.tex
else
  pdflatex -interaction=nonstopmode -halt-on-error main.tex
  bibtex main
  pdflatex -interaction=nonstopmode -halt-on-error main.tex
  pdflatex -interaction=nonstopmode -halt-on-error main.tex
fi

echo "Built $(pwd)/main.pdf"
