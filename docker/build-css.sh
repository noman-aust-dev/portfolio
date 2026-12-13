#!/bin/sh
# Makes the site's stylesheet, assets/css/style.css in <folder>, with Tailwind CSS: from
# tailwind.css and the classes written in public/. Run by the Dockerfile's css stage in the
# project's copy; the test and runtime stages lay <folder> over public/.
#
#   build-css <folder>
#
# A site made before Tailwind has no tailwind.css: nothing is made, and the stylesheet it has in
# public/ is served as it is.
set -eu

out="${1:?usage: build-css <folder>}"

mkdir -p "$out"
[ -f tailwind.css ] || exit 0

if [ -e public/assets/css/style.css ]; then
    echo 'public/assets/css/style.css: the build makes this file from tailwind.css, so it is not written by hand. Move its styles into tailwind.css, or into classes on the pages, and delete it.' >&2
    exit 1
fi

mkdir -p "$out/assets/css"
if ! NO_COLOR=1 tailwindcss --input tailwind.css --output "$out/assets/css/style.css" --minify; then
    echo 'Tailwind CSS could not make the stylesheet from tailwind.css: its error is above.' >&2
    exit 1
fi
