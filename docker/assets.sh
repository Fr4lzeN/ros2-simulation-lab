#!/bin/bash
set -eo pipefail
mkdir -p /opt/models
cd /opt/models
fuel=https://fuel.gazebosim.org/1.0/OpenRobotics/models
fetch() {
    curl --fail --location --retry 5 --connect-timeout 20 --max-time 300 "$1" -o "$2"
    echo "$3  $2" | sha256sum --check
}
fetch https://raw.githubusercontent.com/gazebosim/gz-sim/c4ce695883f80b9642e21ce66d6fb8aa783d8969/examples/worlds/multicopter_velocity_control.sdf \
    multicopter.sdf 207e3c316b341ed06d322f0613e156e0d5816a2aee369a0ff317c28b65de4d4d
fetch "$fuel/X3%20UAV/4/X3%20UAV.zip" x3.zip c995a307936ce7df5a544e6c89b0396d054befa6ff5fbdbf262949b59cc12247
fetch "$fuel/X4%20UAV%20Config%201/16/X4%20UAV%20Config%201.zip" X4.zip 5992497f150105f4399ae0b03002f3d1552aa5e5c41f5aeb09a9b01294e6bdf2
for i in x3 X4; do
    unzip -q "$i.zip" -d "$i"
    test -f "$i/model.sdf"
    rm "$i.zip"
done
