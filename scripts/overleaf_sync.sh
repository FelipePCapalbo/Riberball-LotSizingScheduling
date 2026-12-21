#!/bin/sh
cd "$(git rev-parse --show-toplevel)/dissertacao"
project_id=$(sed -n 's/.*"projectId": "\(.*\)".*/\1/p' .olcli.json)
remote_dir=$(mktemp -d)
olcli pull --force "$project_id" "$remote_dir" > /dev/null
conflicts=""
for remote_file in $(cd "$remote_dir" && find . -type f ! -path './.olcli*' | sed 's|^\./||'); do
  if [ ! -f "$remote_file" ] && [ -f ".olcli-base/$remote_file" ]; then
    echo "overleaf: apagado no repositorio, sera apagado no Overleaf: $remote_file"
  elif [ ! -f "$remote_file" ]; then
    mkdir -p "$(dirname "$remote_file")"
    cp "$remote_dir/$remote_file" "$remote_file"
    echo "overleaf: novo arquivo trazido do Overleaf: $remote_file"
  elif [ -f ".olcli-base/$remote_file" ] && ! cmp -s "$remote_dir/$remote_file" ".olcli-base/$remote_file"; then
    if cmp -s "$remote_file" ".olcli-base/$remote_file"; then
      cp "$remote_dir/$remote_file" "$remote_file"
      echo "overleaf: edicao do Overleaf trazida: $remote_file"
    elif ! cmp -s "$remote_file" "$remote_dir/$remote_file"; then
      if git merge-file -L local -L base -L overleaf "$remote_file" ".olcli-base/$remote_file" "$remote_dir/$remote_file"; then
        echo "overleaf: edicoes dos dois lados juntadas: $remote_file"
      else
        conflicts="$conflicts $remote_file"
      fi
    fi
  fi
done
rm -rf "$remote_dir"
if [ -n "$conflicts" ]; then
  echo "overleaf: conflito entre o Overleaf e o repositorio em:$conflicts"
  echo "overleaf: resolva as marcas <<<<<<< nesses arquivos e rode scripts/overleaf_sync.sh de novo; nada foi enviado"
  exit 1
fi
olcli push --ot --delete --no-default-ignore . | tail -1
git status --short .
