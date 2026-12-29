#!/bin/bash
set -eo pipefail
curl --retry 4 -fsSL https://codeload.github.com/novnc/noVNC/tar.gz/refs/tags/v1.5.0 -o /tmp/novnc.tgz
echo '6a73e41f98388a5348b7902f54b02d177cb73b7e5eb0a7a0dcf688cc2c79b42a  /tmp/novnc.tgz' | sha256sum -c
mkdir -p /opt/novnc
tar xzf /tmp/novnc.tgz --strip-components=1 -C /opt/novnc
rm /tmp/novnc.tgz
