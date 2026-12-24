# CyberZro OS, built on Aurora (KDE, developer edition, open NVIDIA driver)
FROM scratch AS ctx
COPY build_files /build
COPY system_files /system_files

FROM ghcr.io/ublue-os/aurora-dx-nvidia-open:stable

RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=cache,dst=/var/cache \
    --mount=type=cache,dst=/var/log \
    --mount=type=tmpfs,dst=/tmp \
    /ctx/build/build.sh

RUN bootc container lint
