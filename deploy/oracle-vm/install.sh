#!/bin/bash
set -e

str_repository_url=https://github.com/FelipePCapalbo/Riberball-LotSizingScheduling.git
str_deploy_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-venv git

for str_environment in main dev; do
    if [ ! -d "/home/ubuntu/riberball-$str_environment" ]; then
        git clone --quiet --branch "$str_environment" "$str_repository_url" "/home/ubuntu/riberball-$str_environment"
    fi
    if [ ! -f "/home/ubuntu/riberball-$str_environment/backend/.env" ]; then
        echo "missing /home/ubuntu/riberball-$str_environment/backend/.env"
    fi
done

if [ ! -x /opt/oci-cli/bin/oci ]; then
    sudo python3 -m venv /opt/oci-cli
    sudo /opt/oci-cli/bin/pip install --quiet oci-cli
fi

sudo cp "$str_deploy_dir/riberball@.service" /etc/systemd/system/
sudo cp "$str_deploy_dir/riberball-idle-shutdown.service" /etc/systemd/system/
sudo cp "$str_deploy_dir/riberball-idle-shutdown.timer" /etc/systemd/system/
sudo cp "$str_deploy_dir/riberball_idle_shutdown.sh" /usr/local/bin/riberball_idle_shutdown.sh
sudo mkdir -p /var/lib/riberball-idle
date +%s | sudo tee /var/lib/riberball-idle/last_active > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable riberball@main riberball@dev riberball-idle-shutdown.timer
sudo systemctl restart riberball@main riberball@dev riberball-idle-shutdown.timer
