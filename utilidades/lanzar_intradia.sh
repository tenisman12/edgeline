#!/usr/bin/env bash
# utilidades/lanzar_intradia.sh [minutos]
# Lanza cuotas.yml (resultados, momios, predicciones, calificacion y lectura) si ni ella ni actualizar.yml han salido en los
# ultimos N minutos (75 por defecto) y ninguna esta corriendo o en cola. GitHub se salta corridas programadas; cualquier
# workflow con permiso "actions: write" y GH_TOKEN puede llamarlo al terminar. No se encadena: cuotas.yml no lo llama.
set -eu
min="${1:-75}"
repo="${GITHUB_REPOSITORY:-tenisman12/edgeline}"
corte="$(date -u -d "$min minutes ago" +%Y-%m-%dT%H:%M:%SZ)"
for wf in cuotas.yml actualizar.yml; do
  n="$(gh api "repos/$repo/actions/workflows/$wf/runs?per_page=5" \
        --jq "[.workflow_runs[] | select(.status != \"completed\" or .created_at > \"$corte\")] | length")"
  if [ "$n" != "0" ]; then echo "$wf ya corrio o esta en curso (ultimos $min min): no se lanza nada."; exit 0; fi
done
gh api -X POST "repos/$repo/actions/workflows/cuotas.yml/dispatches" -f ref=main
echo "Corrida intradia lanzada: llevaba mas de $min min sin salir."
