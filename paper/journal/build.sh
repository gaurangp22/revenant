#!/usr/bin/env bash
set -e
export PATH="$HOME/.TinyTeX/bin/x86_64-linux:$PATH"
cd "$(dirname "$0")"
pdflatex -interaction=nonstopmode main_tse.tex > build.log 2>&1 || true
bibtex main_tse >> build.log 2>&1 || true
pdflatex -interaction=nonstopmode main_tse.tex >> build.log 2>&1 || true
pdflatex -interaction=nonstopmode main_tse.tex >> build.log 2>&1
ls -lh main_tse.pdf
grep -E "Output written|Warning|Error|! " build.log | tail -n 40 || true
