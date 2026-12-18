{{- define "guess-game.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "guess-game.commonLabels" -}}
helm.sh/chart: {{ include "guess-game.chart" . }}
app.kubernetes.io/name: guess-game
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}

{{- define "guess-game.image" -}}
{{- printf "%s:%s@%s" .repository .tag .digest -}}
{{- end -}}
