FROM postgres:18.6-alpine3.24@sha256:123b17998ccaf47e53b502e8c6a1e79afd8f579c6f3eec83c563da026f957395 AS vector-build
# DL3003: the pgvector make steps need one working directory inside this single build layer.
# DL4006: the only pipe feeds the pinned checksum to sha256sum, which fails the layer on mismatch.
# hadolint ignore=DL3003,DL4006
RUN apk add --no-cache build-base=0.5-r4 clang21=21.1.8-r3 llvm21-dev=21.1.8-r1 \
    && wget -O /tmp/pgvector.tar.gz https://codeload.github.com/pgvector/pgvector/tar.gz/refs/tags/v0.8.7 \
    && echo 'cac0b10c360f05b2d521200105ba3697e773d4cd3731f5a915a7e37ebe0bea85  /tmp/pgvector.tar.gz' | sha256sum -c - \
    && tar -xzf /tmp/pgvector.tar.gz -C /tmp \
    && cd /tmp/pgvector-0.8.7 \
    && make -j1 OPTFLAGS="" \
    && make DESTDIR=/extension install \
    && mkdir -p /extension/usr/share/doc/pgvector \
    && cp LICENSE README.md /extension/usr/share/doc/pgvector/ \
    && apk info -v > /extension/usr/share/doc/pgvector/build-packages.txt

FROM postgres:18.6-alpine3.24@sha256:123b17998ccaf47e53b502e8c6a1e79afd8f579c6f3eec83c563da026f957395
COPY --from=vector-build /extension/ /
# Root startup/ownership repair is unsupported; preserve XML, ICU and the official entrypoint.
# Runtime packages are pinned to their fixed Alpine security versions until the trixie move (M1-4).
RUN apk add --no-cache libxml2=2.13.9-r5 brotli-libs=1.2.1-r0 \
    zlib=1.4-r0 musl=1.2.6-r3 musl-utils=1.2.6-r3 libcurl=8.23.0-r0 \
    krb5-libs=1.22.3-r0 libxslt=1.1.43-r4 \
    busybox=1.37.0-r32 busybox-binsh=1.37.0-r32 ssl_client=1.37.0-r32 \
    libcrypto3=3.5.10-r0 libssl3=3.5.10-r0 \
    && rm /usr/local/bin/gosu \
    && test "$(id -u postgres)" = 70 && test "$(id -g postgres)" = 70 \
    && apk info -v > /usr/share/assistant-postgres-packages.txt
COPY infra/docker/postgres/project-postgres-bootstrap.psql infra/docker/postgres/project-pg_hba.conf /usr/local/share/portfolio-postgres/
LABEL org.opencontainers.image.source="https://github.com/gonzalomartinperez/portfolio-assistant-api"
# The official entrypoint skips root ownership repair when already non-root.
USER 70:70
