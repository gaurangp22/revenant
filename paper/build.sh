#!/usr/bin/env bash
set -e
export PATH="$HOME/.TinyTeX/bin/x86_64-linux:$PATH"
cd "$(dirname "$0")"
pdflatex -interaction=nonstopmode revenant.tex > build.log 2>&1 || true
bibtex revenant >> build.log 2>&1 || true
pdflatex -interaction=nonstopmode revenant.tex >> build.log 2>&1 || true
pdflatex -interaction=nonstopmode revenant.tex >> build.log 2>&1
ls -lh revenant.pdf
grep -E "Output written|Warning|Error|! " build.log | tail -n 40 || true
