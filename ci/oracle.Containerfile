FROM docker.io/library/ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b
# The packages are Ubuntu's as its snapshot archive stood at 20261129T000000Z, the
# closure hoard-oracle.toml's packages_sha256 pins. The image fetches nothing: every
# .deb it installs is a file of ci/oracle-inputs.lock, which names each by its size
# and SHA512 from Ubuntu's signed Packages index, fetched before the build by
# ci/oracle-inputs (the Actions cache, the archive's pool, Launchpad's librarian or
# the snapshot) into ci/inputs/debs/. ci/oracle-image builds this with --network=none.
# The packages asked for were: build-essential binutils clang lld ca-certificates
# curl gnupg texinfo info python3 time bzip2 xz-utils zstd libacl1-dev libattr1-dev
# libselinux1-dev.
COPY inputs/debs/ /pins/debs/
ENV TMPDIR=/work-tmp LC_ALL=C TZ=UTC SHELL=/bin/sh
RUN mkdir -p /work-tmp /build-home && \
    DEBIAN_FRONTEND=noninteractive apt-get -o Dir::Temp=/work-tmp install -y --no-install-recommends /pins/debs/*.deb && \
    dpkg-query -W > /opt/oracle-packages.tsv && \
    rm -rf /var/lib/apt/lists/* /pins
ENV HOME=/build-home
WORKDIR /work
