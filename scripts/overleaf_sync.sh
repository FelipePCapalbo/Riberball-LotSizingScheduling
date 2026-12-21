#!/bin/sh
cd "$(git rev-parse --show-toplevel)/dissertacao"
olcli pull .
olcli push --ot --delete --no-default-ignore .
git status --short .
