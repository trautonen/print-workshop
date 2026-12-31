# The images that `workshop slice` runs, with one final stage per slicer. The base image,
# the two AppImages and the OrcaSlicer profiles are pinned.
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09 AS base
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libegl1 \
        libgl1 \
        libgstreamer-plugins-base1.0-0 \
        libgstreamer1.0-0 \
        libgtk-3-0t64 \
        libopengl0 \
        libsm6 \
        libwayland-server0 \
        libwebkit2gtk-4.1-0 \
        python3 \
        squashfs-tools \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work

FROM scratch AS bambu-download
ADD --checksum=sha256:7a94fed5e851157dd6ec18877a7657dd6d6407284c592736d3144555ed5bc04c \
    https://github.com/bambulab/BambuStudio/releases/download/v02.09.02.65/BambuStudio_ubuntu24.04-v02.09.02.65-20261208142859.AppImage \
    /slicer.AppImage

FROM scratch AS orca-download
ADD --checksum=sha256:9b54233d2d9bea7f670a5a80db4b4c27c8368e9f07950832caf476ea811586d6 \
    https://github.com/OrcaSlicer/OrcaSlicer/releases/download/v2.5.5/OrcaSlicer_Linux_AppImage_Ubuntu2404_V2.5.5.AppImage \
    /slicer.AppImage

# An AppImage is an ELF program followed by a squashfs file system, which starts at byte 944632 in both downloads.
# unsquashfs unpacks it without running the AppImage, whose magic bytes make emulated execution fail.
FROM base AS bambu
RUN --mount=type=bind,from=bambu-download,source=/slicer.AppImage,target=/tmp/slicer.AppImage \
    unsquashfs -no-progress -offset 944632 -dest /opt/slicer /tmp/slicer.AppImage
LABEL workshop.slicer.version="02.09.02.65"
ENV PROFILES_FOLDER=/opt/slicer/resources/profiles/BBL
COPY slice_file.py /opt/workshop/
ENTRYPOINT ["python3", "/opt/workshop/slice_file.py"]

FROM base AS orca
RUN --mount=type=bind,from=orca-download,source=/slicer.AppImage,target=/tmp/slicer.AppImage \
    unsquashfs -no-progress -offset 944632 -dest /opt/slicer /tmp/slicer.AppImage
# The AppImage holds the profiles only in a binary form. The commit is that of the tag v2.5.5.
ADD https://github.com/OrcaSlicer/OrcaSlicer.git#3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a:resources/profiles /opt/profiles
LABEL workshop.slicer.version="2.5.5"
ENV PROFILES_FOLDER=/opt/profiles/BBL
COPY slice_file.py /opt/workshop/
ENTRYPOINT ["python3", "/opt/workshop/slice_file.py"]
