#!/bin/sh
# Puts finode's dashboard and alerts (observability/) into a Grafana, or brings them up to date there. Run it again
# after changing one of the files. Needs curl. Usage: scripts/grafana.sh, with these set:
#   GRAFANA_URL           its address, e.g. https://NAME.grafana.net
#   GRAFANA_TOKEN         a service account's token (role Admin, as it adds where alerts are sent)
#   GRAFANA_ALERT_EMAIL   who the alerts go to
#   GRAFANA_METRICS_UID, GRAFANA_LOGS_UID   its data sources (default: Grafana Cloud's own)
set -eu

url="${GRAFANA_URL:?set GRAFANA_URL}"
url="${url%/}"
: "${GRAFANA_TOKEN:?set GRAFANA_TOKEN}" "${GRAFANA_ALERT_EMAIL:?set GRAFANA_ALERT_EMAIL}"
files="$(dirname "$0")/../observability"

# The token goes in on standard input, or anyone on this machine could read it in the list of processes.
send() { # method, path, body
    answer=$(printf 'header = "Authorization: Bearer %s"\n' "$GRAFANA_TOKEN" |
        curl --config - --silent --show-error --fail-with-body \
            --request "$1" "$url$2" --header 'Content-Type: application/json' \
            --header 'X-Disable-Provenance: true' --data-binary "$3" 2>&1) || {
        echo "$1 $2: $answer" >&2
        return 1
    }
}

filled() {
    sed -e "s/\${METRICS_UID}/${GRAFANA_METRICS_UID:-grafanacloud-prom}/g" \
        -e "s/\${LOGS_UID}/${GRAFANA_LOGS_UID:-grafanacloud-logs}/g" "$files/$1"
}

contact=$(printf '{"uid":"finode","name":"finode","type":"email","settings":{"addresses":"%s"}}' "$GRAFANA_ALERT_EMAIL")

# What is there already is changed, else it is added.
send PUT /api/folders/finode '{"title":"finode","overwrite":true}' 2>/dev/null || send POST /api/folders '{"uid":"finode","title":"finode"}'
send PUT /api/v1/provisioning/contact-points/finode "$contact" 2>/dev/null || send POST /api/v1/provisioning/contact-points "$contact"
send POST /api/dashboards/db "$(filled dashboard.json)"
send PUT /api/v1/provisioning/folder/finode/rule-groups/finode "$(filled alerts.json)"
echo "Done: $url/d/finode"
