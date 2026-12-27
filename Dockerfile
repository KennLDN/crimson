# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
#
# Multi-stage clean-room build for Crimson (pure native Blood server) + standalone crimson-bedrock plugin.
# Stage 2 (mc-data) uses JDK 25 ONLY at build time to compile runtime tables from official MC 26.4.1 server.jar.
# Final `prod` stage contains ZERO Java runtime.

# ---- Stage 1: Fetch standalone crimson-bedrock plugin repo ----
FROM debian:bookworm-slim AS bedrock-src
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
ARG BEDROCK_PLUGIN_REPO="https://git.kenn.to/kenn/crimson-bedrock.git"
ARG BEDROCK_PLUGIN_REF="main"
ARG BEDROCK_PLUGIN_REV="9e1a5d3"
RUN git clone --depth 1 --branch "${BEDROCK_PLUGIN_REF}" "${BEDROCK_PLUGIN_REPO}" /bedrock-src

# ---- Stage 2: Build-time MC 26.4.1 & Bedrock 26.52 data table compiler ----
FROM eclipse-temurin:25-jdk-noble AS mc-data
RUN apt-get update && apt-get install -y --no-install-recommends python3 curl ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY tools/ ./tools/
COPY pkgs/ ./pkgs/
COPY src/worldgen/ ./src/worldgen/
COPY --from=bedrock-src /bedrock-src/tools/setup_bedrock_data.py ./tools/setup_bedrock_data.py
ARG MC_SERVER_URL="https://piston-data.mojang.com/v1/objects/20079a472e74225dc17f924ae69eb7710b372f58/server.jar"
ARG MC_SERVER_SHA1="20079a472e74225dc17f924ae69eb7710b372f58"
RUN curl -fsSL "${MC_SERVER_URL}" -o /tmp/server-26.4.1.jar \
    && echo "${MC_SERVER_SHA1}  /tmp/server-26.4.1.jar" | sha1sum -c - \
    && python3 tools/setup_mc_data.py /tmp/server-26.4.1.jar \
    && python3 tools/setup_bedrock_data.py --download \
    && rm -f /tmp/server-26.4.1.jar

# ---- Stage 3: Pure native Rust crimson-bedrock plugin builder ----
FROM rust:1-bookworm AS rust-builder
RUN apt-get update && apt-get install -y --no-install-recommends libssl-dev pkg-config && rm -rf /var/lib/apt/lists/*
WORKDIR /build/crimson-bedrock
COPY --from=bedrock-src /bedrock-src/Cargo.toml /bedrock-src/Cargo.lock* ./
COPY --from=bedrock-src /bedrock-src/src ./src
RUN cargo build --release

# ---- Stage 4: Pure native Blood v0.0.20 Crimson server builder (Clang 18 + LLD) ----
FROM ubuntu:24.04 AS blood-builder
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates clang lld libc6-dev && rm -rf /var/lib/apt/lists/*
RUN curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh \
    && sh install.sh --version 0.0.20 \
    && rm -f install.sh
ENV PATH="/root/.blood/bin:${PATH}"
WORKDIR /build
COPY workspace.blood package.blood ./
COPY csrc/ ./csrc/
COPY plugins/crimson_plugin.h ./plugins/crimson_plugin.h
COPY pkgs/ ./pkgs/
COPY src/ ./src/
COPY --from=mc-data /build/src/worldgen/wg_density_gen.blood ./src/worldgen/wg_density_gen.blood
COPY --from=mc-data /build/src/worldgen/wg_surface_rules_gen.blood ./src/worldgen/wg_surface_rules_gen.blood
RUN blood build --release --opt=3

# ---- Stage 5: Minimal pure-native production runtime (ZERO Java!) ----
FROM ubuntu:24.04 AS prod
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl libssl3t64 zlib1g tzdata \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /data
COPY --from=blood-builder /build/crimson /opt/crimson/crimson
COPY --from=rust-builder /build/crimson-bedrock/target/release/libcrimson_bedrock.so /opt/crimson/plugins/crimson_bedrock.so
COPY --from=mc-data /build/data /opt/crimson/data
COPY docker/entrypoint.sh /opt/crimson/entrypoint.sh
RUN chmod +x /opt/crimson/crimson /opt/crimson/entrypoint.sh
EXPOSE 25565/tcp 19132/tcp 19132/udp 19133/udp
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${BEDROCK_PORT:-19132}/v1/join" | grep -q '"protocol":2193'
ENTRYPOINT ["/opt/crimson/entrypoint.sh"]
