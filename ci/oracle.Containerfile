FROM docker.io/library/ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b
# Adapted from scent's snapshot bootstrap at 19e0148061df; own build tooling.
COPY bootstrap/ca-certificates_20260816ubuntu0.24.04.2_all.deb /pins/ca.deb
# The snapshot mirror sometimes answers 503: each fetch is retried a bounded
# number of times with growing pauses, and the last failure names itself.
COPY apt-retry /pins/apt-retry
ENV TMPDIR=/work-tmp LC_ALL=C TZ=UTC SHELL=/bin/sh
RUN mkdir -p /work-tmp /build-home /etc/ssl/certs && \
    for pass in 1 2; do printf '%s  %s\n' f9fbacd417b515450b831032cc39d18059e9874e67525679a43c16071dabf9a0 /pins/ca.deb | sha256sum -c -; done && \
    dpkg-deb -x /pins/ca.deb /pins/ca && \
    find /pins/ca/usr/share/ca-certificates -name '*.crt' -type f -exec cat {} + > /etc/ssl/certs/ca-certificates.crt && \
    test -s /etc/ssl/certs/ca-certificates.crt && \
    sh /pins/apt-retry 5 apt-get -o Acquire::Retries=3 -o Dir::Temp=/work-tmp -o APT::Update::Error-Mode=any update --snapshot 20261129T000000Z && \
    DEBIAN_FRONTEND=noninteractive sh /pins/apt-retry 5 apt-get -o Acquire::Retries=3 -o Dir::Temp=/work-tmp --snapshot 20261129T000000Z install -y --no-install-recommends \
      build-essential binutils clang lld ca-certificates curl gnupg texinfo info python3 time bzip2 xz-utils zstd libacl1-dev libattr1-dev libselinux1-dev && \
    dpkg-query -W > /opt/oracle-packages.tsv && \
    rm -rf /var/lib/apt/lists/* /pins
ENV HOME=/build-home
WORKDIR /work
