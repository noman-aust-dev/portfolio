# syntax=docker/dockerfile:1

# Qcloud static site template image.
#
#   tailwind the Tailwind CSS compiler for this server's processor: one file from its release,
#            checked against the release's checksum, so the build cache keeps it whatever else
#            changes and a deploy downloads it once
#   css      /assets/css/style.css, made by the compiler from tailwind.css and the classes the
#            pages in public/ use. A site made before Tailwind has no tailwind.css: nothing is
#            made, and its own stylesheet in public/ is served as it is
#   test     the site check (docker/check-site.py) over the pages and the stylesheet made for
#            them, built and run only by bin/test; Python's standard library only, so it needs
#            nothing from the network
#   runtime  Caddy serving the pages in public/ and the stylesheet, plain HTTP on port 8080,
#            behind the server's web proxy, which serves HTTPS with the certificates. The same
#            caddy:2-alpine image the proxy runs, so the server already has it.
#
# The test stage comes after the stylesheet's and before the site's, so that the last stage,
# which a plain build targets, is the site's image. Only public/ and the stylesheet go into
# either image: nothing else of the project, and no secrets.

# Given by the build: amd64 or arm64.
ARG TARGETARCH

# ---- tailwind: the compiler, for the build's processor ---------------------------------------
FROM scratch AS tailwind-amd64
ADD --checksum=sha256:a04d34ceacc8f52cbe8920ad846cdeb61d3d0021dba32db0d1f77c9d9fad7a6c --chmod=755 \
    https://github.com/tailwindlabs/tailwindcss/releases/download/v4.3.3/tailwindcss-linux-x64-musl /tailwindcss

FROM scratch AS tailwind-arm64
ADD --checksum=sha256:71ea4be79c9de9827545682df3e040053fb535d37c71ed2cfdedf9385a0868e0 --chmod=755 \
    https://github.com/tailwindlabs/tailwindcss/releases/download/v4.3.3/tailwindcss-linux-arm64-musl /tailwindcss

FROM tailwind-${TARGETARCH} AS tailwind

# ---- css: the site's stylesheet --------------------------------------------------------------
FROM caddy:2-alpine AS css

# The compiler needs the C++ standard library, which Alpine keeps apart.
RUN apk add --no-cache libstdc++
COPY --from=tailwind /tailwindcss /usr/local/bin/tailwindcss
COPY docker/build-css.sh /usr/local/bin/build-css

WORKDIR /site
COPY public ./public
# tailwind.cs[s] copies the file when there is one, and nothing when there is not.
COPY tailwind.cs[s] ./

RUN sh /usr/local/bin/build-css /out

# ---- test: the site check, run by bin/test ---------------------------------------------------
FROM python:3.13-alpine AS test

WORKDIR /check
COPY docker/check-site.py /usr/local/bin/check-site
COPY public ./public
COPY --from=css /out/ ./public/

USER nobody

CMD ["python3", "/usr/local/bin/check-site", "public"]

# ---- runtime ---------------------------------------------------------------------------------
FROM caddy:2-alpine AS runtime

ARG USER=site

# Run as a non-root user. Caddy keeps its own state in /data and /config (no certificates: the
# server's web proxy has them).
RUN adduser -D -H -s /sbin/nologin ${USER} \
    && mkdir -p /data/caddy /config/caddy \
    && chown -R ${USER}:${USER} /data /config

COPY docker/Caddyfile /etc/caddy/Caddyfile
COPY public /srv
COPY --from=css /out/ /srv/

USER ${USER}

EXPOSE 8080

CMD ["caddy", "run", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]
